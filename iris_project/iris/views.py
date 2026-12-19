
import hashlib
import json
import logging
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import DatabaseError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse, FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (
    Investigation,
    ChecklistItem,
    LogFile,
    Event,
    RejectedRecord,
    Finding,
    EvidenceItem,
    CustodyEntry,
)
from .parsing import read_upload, FileValidationError
from .detection.engine import run_detection
from .rag.ingestion import register_pending_document


logger = logging.getLogger(__name__)


CHECKLIST = [
    "Identify and scope affected accounts",
    "Review suspicious source IP addresses",
    "Reset credentials of affected accounts",
    "Revoke active sessions and tokens",
    "Review and revert unauthorised role changes",
    "Block or rate-limit malicious source IPs",
    "Preserve relevant logs and evidence",
    "Notify the team lead and stakeholders",
]


# ============================================================
# SUPABASE STORAGE HELPERS
# ============================================================

def sha256_bytes(data):
    """Calculate SHA-256 directly from file bytes."""
    return hashlib.sha256(data).hexdigest()


def _actor_name(request):
    return (
        request.user.get_full_name()
        or request.user.email
        or request.user.get_username()
    )[:80]


def _owned_investigation(request, case_id):
    return get_object_or_404(
        Investigation,
        pk=case_id,
        owner=request.user,
    )


def hash_storage_file(storage_name):
    """Calculate SHA-256 by reading a file from Supabase Storage."""
    digest = hashlib.sha256()

    with default_storage.open(storage_name, "rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def save_uploaded_bytes(data, original_name):
    """
    Upload file bytes to the configured default storage backend.
    The returned name is the actual storage key and must be saved
    in EvidenceItem.stored_name.
    """
    extension = Path(original_name).suffix.lower()
    storage_name = f"evidence/{uuid.uuid4().hex}{extension}"

    saved_name = default_storage.save(
        storage_name,
        ContentFile(data),
    )

    return saved_name


def delete_stored_file(storage_name):
    """Delete an uploaded object from Supabase Storage."""
    if storage_name:
        default_storage.delete(storage_name)


def _register_rag_upload_source(case, source_type, source_id, title, digest):
    if not settings.RAG_ENABLED:
        return
    try:
        register_pending_document(
            case,
            source_type,
            source_id,
            title,
            digest,
            original_filename=title,
        )
    except DatabaseError:
        logger.warning(
            "RAG source registration failed after a successful upload "
            "(investigation_id=%s, source_type=%s, source_id=%s).",
            case.pk,
            source_type,
            source_id,
        )


# ============================================================
# HOME AND INVESTIGATIONS
# ============================================================

def home(request):
    cases = Investigation.objects.annotate(
        event_count=Count("events", distinct=True),
        finding_count=Count("findings", distinct=True),
    ).filter(owner=request.user).order_by("-created_at")

    return render(request, "iris/home.html", {"cases": cases})


@require_POST
def create_investigation(request):
    title = request.POST.get("title", "").strip()
    description = request.POST.get("description", "").strip()

    if not title or len(title) > 120:
        messages.error(
            request,
            "Enter an investigation title (maximum 120 characters).",
        )
        return redirect("home")

    with transaction.atomic():
        case = Investigation.objects.create(
            title=title,
            description=description,
            owner=request.user,
        )

        ChecklistItem.objects.bulk_create([
            ChecklistItem(
                investigation=case,
                position=i + 1,
                title=item_title,
            )
            for i, item_title in enumerate(CHECKLIST)
        ])

    return redirect("overview", case_id=case.pk)


def overview(request, case_id):
    case = _owned_investigation(request, case_id)

    severity = {
        value: case.findings.filter(severity=value).count()
        for value in ["Critical", "High", "Medium"]
    }

    done = case.checklist_items.filter(status="completed").count()

    context = {
        "case": case,
        "events": case.events.count(),
        "rejected": RejectedRecord.objects.filter(
            log_file__investigation=case
        ).count(),
        "severity": severity,
        "evidence_count": case.evidence.count(),
        "done": done,
        "total_checklist": 8,
    }

    return render(request, "iris/overview.html", context)


# ============================================================
# LOGS
# ============================================================

def logs_page(request, case_id):
    case = _owned_investigation(request, case_id)

    findings = case.findings.prefetch_related("events").order_by(
        "severity",
        "first_seen",
    )

    files = case.log_files.select_related("evidence").order_by(
        "-uploaded_at"
    )

    rejected = (
        RejectedRecord.objects
        .filter(log_file__investigation=case)
        .select_related("log_file")
        .order_by("log_file__uploaded_at", "record_number")[:100]
    )

    return render(
        request,
        "iris/logs.html",
        {
            "case": case,
            "findings": findings,
            "files": files,
            "rejected": rejected,
            "notes": case.analysis_notes,
        },
    )


@require_POST
def upload_log(request, case_id):
    case = _owned_investigation(request, case_id)
    upload = request.FILES.get("log_file")

    if not upload:
        messages.error(request, "Choose a CSV or JSON file.")
        return redirect("logs", case_id=case.pk)

    try:
        fmt, total, valid, rejected, warnings, data = read_upload(upload)
    except FileValidationError as exc:
        messages.error(request, str(exc))
        return redirect("logs", case_id=case.pk)

    stored = None

    try:
        with transaction.atomic():
            # Upload to Supabase Storage.
            stored = save_uploaded_bytes(data, upload.name)

            # Hash the original bytes.
            original_hash = sha256_bytes(data)

            evidence = EvidenceItem.objects.create(
                investigation=case,
                category="source_log",
                original_filename=upload.name,
                stored_name=stored,
                size_bytes=len(data),
                description="Automatically registered source log",
                sha256_original=original_hash,
                uploaded_by=_actor_name(request),
            )

            CustodyEntry.objects.create(
                evidence=evidence,
                action="uploaded",
                actor=_actor_name(request),
                hash_at_action=evidence.sha256_original,
                notes="Source log uploaded and registered.",
            )

            log = LogFile.objects.create(
                investigation=case,
                evidence=evidence,
                format=fmt,
                total_records=total,
                valid_records=len(valid),
                rejected_records=len(rejected),
                warnings=warnings,
            )

            events = []

            for row in valid:
                username = row.get("username")
                user_id = row.get("user_id")
                account = (username or user_id or "").lower()

                events.append(
                    Event(
                        investigation=case,
                        log_file=log,
                        record_number=row["_record_number"],
                        timestamp=row["timestamp"],
                        event_type=row["event_type"],
                        action=row["action"],
                        status=row["status"],
                        user_id=user_id,
                        username=username,
                        account_key=account,
                        source_ip=row.get("source_ip"),
                        device_id=row.get("device_id"),
                        old_role=row.get("old_role"),
                        new_role=row.get("new_role"),
                        target_user=row.get("target_user"),
                        message=row.get("message"),
                        raw_data=row["_raw"],
                    )
                )

            Event.objects.bulk_create(events, batch_size=1000)

            RejectedRecord.objects.bulk_create([
                RejectedRecord(
                    log_file=log,
                    record_number=item["record_number"],
                    reason=item["reason"],
                    raw_content=item["raw_content"],
                )
                for item in rejected
            ])

            run_analysis(case)

    except Exception as exc:
        # A database rollback does not automatically remove an S3 object.
        if stored:
            try:
                delete_stored_file(stored)
            except Exception:
                pass

        messages.error(
            request,
            "Upload could not be completed; no partial upload was kept. "
            f"Details: {exc}",
        )
        return redirect("logs", case_id=case.pk)

    messages.success(
        request,
        f"Upload complete: {total} total, {len(valid)} valid, "
        f"{len(rejected)} rejected. "
        f"{case.findings.count()} findings currently recorded.",
    )
    _register_rag_upload_source(
        case,
        "log_file",
        log.pk,
        upload.name,
        evidence.sha256_original,
    )

    return redirect("logs", case_id=case.pk)


def run_analysis(case):
    case.findings.all().delete()

    findings, notes = run_detection(
        list(case.events.select_related("log_file").all())
    )

    for item in findings:
        finding = Finding.objects.create(
            investigation=case,
            rule_id=item["rule_id"],
            title=item["title"],
            severity=item["severity"],
            explanation=item["explanation"],
            account_key=item["account_key"],
            source_ip=item["source_ip"],
            first_seen=item["first_seen"],
            last_seen=item["last_seen"],
        )

        finding.events.set(item["events"])

    case.analysis_notes = notes
    case.last_analyzed_at = timezone.now()
    case.save(update_fields=["analysis_notes", "last_analyzed_at"])


@require_POST
def rerun_analysis(request, case_id):
    case = _owned_investigation(request, case_id)

    run_analysis(case)

    messages.success(
        request,
        "Analysis rerun complete. Findings were rebuilt without duplicates.",
    )

    return redirect("logs", case_id=case.pk)


def finding_detail(request, case_id, finding_id):
    case = _owned_investigation(request, case_id)
    finding = get_object_or_404(
        Finding,
        pk=finding_id,
        investigation=case,
    )

    return render(
        request,
        "iris/finding.html",
        {
            "case": case,
            "finding": finding,
            "events": finding.events.select_related("log_file").order_by(
                "timestamp"
            ),
        },
    )


# ============================================================
# TIMELINE AND EVENTS
# ============================================================

def timeline(request, case_id):
    case = _owned_investigation(request, case_id)

    show_all = request.GET.get("all") == "1"
    query = request.GET.get("q", "").strip()

    queryset = (
        case.events
        .select_related("log_file")
        .prefetch_related("findings")
        .order_by("timestamp", "log_file__uploaded_at", "record_number")
    )

    if not show_all:
        queryset = queryset.filter(findings__isnull=False).distinct()

    if query:
        queryset = queryset.filter(
            Q(username__icontains=query)
            | Q(user_id__icontains=query)
            | Q(target_user__icontains=query)
            | Q(source_ip__icontains=query)
        )

    page = Paginator(queryset, 100).get_page(request.GET.get("page"))

    return render(
        request,
        "iris/timeline.html",
        {
            "case": case,
            "page": page,
            "show_all": show_all,
            "q": query,
        },
    )


def event_detail(request, case_id, event_id):
    case = _owned_investigation(request, case_id)
    event = get_object_or_404(
        Event,
        pk=event_id,
        investigation=case,
    )

    return render(
        request,
        "iris/event.html",
        {
            "case": case,
            "event": event,
            "findings": event.findings.all(),
        },
    )


# ============================================================
# EVIDENCE VAULT - SUPABASE STORAGE
# ============================================================

def evidence_list(request, case_id):
    case = _owned_investigation(request, case_id)

    return render(
        request,
        "iris/evidence.html",
        {
            "case": case,
            "items": case.evidence.order_by("-uploaded_at"),
        },
    )


@require_POST
def upload_evidence(request, case_id):
    case = _owned_investigation(request, case_id)

    upload = request.FILES.get("evidence_file")
    description = request.POST.get("description", "").strip()

    if not upload:
        messages.error(request, "Choose an evidence file.")
        return redirect("evidence", case_id=case.pk)

    extension = Path(upload.name).suffix.lower().lstrip(".")

    if extension not in settings.ALLOWED_EVIDENCE_EXTENSIONS:
        messages.error(request, "Unsupported evidence extension.")
        return redirect("evidence", case_id=case.pk)

    if upload.size > settings.MAX_EVIDENCE_BYTES:
        messages.error(
            request,
            "Evidence file exceeds the 10 MB limit.",
        )
        return redirect("evidence", case_id=case.pk)

    data = upload.read()
    stored = None

    try:
        with transaction.atomic():
            # Store the file in Supabase.
            stored = save_uploaded_bytes(data, upload.name)

            original_hash = sha256_bytes(data)

            item = EvidenceItem.objects.create(
                investigation=case,
                category="other",
                original_filename=upload.name,
                stored_name=stored,
                size_bytes=len(data),
                description=description,
                sha256_original=original_hash,
                uploaded_by=_actor_name(request),
            )

            CustodyEntry.objects.create(
                evidence=item,
                action="uploaded",
                actor=_actor_name(request),
                hash_at_action=item.sha256_original,
                notes="Evidence uploaded.",
            )

    except Exception as exc:
        if stored:
            try:
                delete_stored_file(stored)
            except Exception:
                pass

        messages.error(
            request,
            f"Evidence upload failed. Details: {exc}",
        )

        return redirect("evidence", case_id=case.pk)

    messages.success(
        request,
        "Evidence uploaded to Supabase Storage and SHA-256 recorded.",
    )
    _register_rag_upload_source(
        case,
        "evidence",
        item.pk,
        item.original_filename,
        item.sha256_original,
    )

    return redirect(
        "evidence_detail",
        case_id=case.pk,
        evidence_id=item.pk,
    )


def evidence_detail(request, case_id, evidence_id):
    case = _owned_investigation(request, case_id)

    item = get_object_or_404(
        EvidenceItem,
        pk=evidence_id,
        investigation=case,
    )

    return render(
        request,
        "iris/evidence_detail.html",
        {
            "case": case,
            "item": item,
            "custody": item.custody_entries.order_by("timestamp", "id"),
        },
    )


@require_POST
def verify_evidence(request, case_id, evidence_id):
    case = _owned_investigation(request, case_id)

    item = get_object_or_404(
        EvidenceItem,
        pk=evidence_id,
        investigation=case,
    )

    try:
        # Read the actual stored object from Supabase.
        actual = hash_storage_file(item.stored_name)

    except FileNotFoundError:
        messages.error(
            request,
            "Evidence file was not found in Supabase Storage. "
            "Verification was not recorded.",
        )
        return redirect(
            "evidence_detail",
            case_id=case.pk,
            evidence_id=item.pk,
        )

    except Exception as exc:
        messages.error(
            request,
            f"Could not access Supabase Storage. "
            f"Verification was not recorded. Details: {exc}",
        )
        return redirect(
            "evidence_detail",
            case_id=case.pk,
            evidence_id=item.pk,
        )

    result = (
        "match"
        if actual == item.sha256_original
        else "mismatch"
    )

    item.last_verified_at = timezone.now()
    item.last_verification_result = result
    item.last_verified_hash = actual

    item.save(
        update_fields=[
            "last_verified_at",
            "last_verification_result",
            "last_verified_hash",
        ]
    )

    CustodyEntry.objects.create(
        evidence=item,
        action=(
            "verified_match"
            if result == "match"
            else "verified_mismatch"
        ),
        actor=_actor_name(request),
        hash_at_action=actual,
        notes="",
    )

    messages.success(
        request,
        "Integrity verification: "
        + ("Match" if result == "match" else "Mismatch"),
    )

    return redirect(
        "evidence_detail",
        case_id=case.pk,
        evidence_id=item.pk,
    )


@require_POST
def add_custody_note(request, case_id, evidence_id):
    case = _owned_investigation(request, case_id)

    item = get_object_or_404(
        EvidenceItem,
        pk=evidence_id,
        investigation=case,
    )

    note = request.POST.get("notes", "").strip()

    if not note:
        messages.error(request, "Enter a custody note.")
        return redirect(
            "evidence_detail",
            case_id=case.pk,
            evidence_id=item.pk,
        )

    CustodyEntry.objects.create(
        evidence=item,
        action="note_added",
        actor=_actor_name(request),
        notes=note,
    )

    messages.success(request, "Custody note appended.")

    return redirect(
        "evidence_detail",
        case_id=case.pk,
        evidence_id=item.pk,
    )


@require_POST
def download_evidence(request, case_id, evidence_id):
    case = _owned_investigation(request, case_id)

    item = get_object_or_404(
        EvidenceItem,
        pk=evidence_id,
        investigation=case,
    )

    try:
        # Open the private object through Supabase Storage.
        file_obj = default_storage.open(item.stored_name, "rb")

    except FileNotFoundError:
        raise Http404("Stored evidence file not found.")

    CustodyEntry.objects.create(
        evidence=item,
        action="downloaded",
        actor=_actor_name(request),
        notes="Evidence downloaded.",
    )

    response = FileResponse(
        file_obj,
        as_attachment=True,
        filename=item.original_filename,
    )

    response["X-Content-Type-Options"] = "nosniff"

    return response


# ============================================================
# CONTAINMENT CHECKLIST
# ============================================================

def checklist(request, case_id):
    case = _owned_investigation(request, case_id)

    return render(
        request,
        "iris/checklist.html",
        {
            "case": case,
            "items": case.checklist_items.all(),
        },
    )


@require_POST
def update_checklist(request, case_id, item_id):
    case = _owned_investigation(request, case_id)

    item = get_object_or_404(
        ChecklistItem,
        pk=item_id,
        investigation=case,
    )

    status = request.POST.get("status")
    note = request.POST.get("notes", "").strip()

    if status not in {"pending", "completed"}:
        messages.error(request, "Invalid checklist status.")
        return redirect("checklist", case_id=case.pk)

    item.status = status
    item.notes = note
    item.updated_at = timezone.now()

    if status == "completed":
        item.completed_at = timezone.now()
        item.completed_by = _actor_name(request)
    else:
        item.completed_at = None
        item.completed_by = ""

    item.save()

    messages.success(request, "Checklist item updated.")

    return redirect("checklist", case_id=case.pk)


# ============================================================
# FORENSIC REPORT
# ============================================================

def report_page(request, case_id):
    case = _owned_investigation(request, case_id)

    if request.method == "POST":
        case.conclusion = request.POST.get("conclusion", "").strip()
        case.save(update_fields=["conclusion"])
        messages.success(request, "Conclusion saved.")

    return render(
        request,
        "iris/report.html",
        {"case": case},
    )


def generate_report(request, case_id):
    case = _owned_investigation(request, case_id)

    if request.method != "POST":
        return redirect("report", case_id=case.pk)

    case.conclusion = request.POST.get("conclusion", "").strip()
    case.save(update_fields=["conclusion"])

    from .reports import build_pdf

    data = build_pdf(case, analyst=_actor_name(request))

    response = HttpResponse(
        data,
        content_type="application/pdf",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="IRIS-investigation-{case.pk}.pdf"'
    )

    return response
