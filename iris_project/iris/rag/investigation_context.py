import json
import re

from django.db.models import Case, IntegerField, Q, When

from iris.models import (
    CustodyEntry,
    RejectedRecord,
)


def _event_dict(event):
    return {
        "source": f"event:{event.pk}",
        "timestamp": event.timestamp.isoformat(),
        "record_number": event.record_number,
        "log_file_id": event.log_file_id,
        "event_type": event.event_type,
        "action": event.action,
        "status": event.status,
        "account": event.account_key,
        "username": event.username,
        "user_id": event.user_id,
        "source_ip": str(event.source_ip) if event.source_ip else None,
        "device_id": event.device_id,
        "target_user": event.target_user,
        "old_role": event.old_role,
        "new_role": event.new_role,
        "message": event.message,
    }


def _matching_events(case, question):
    queryset = (
        case.events.select_related("log_file")
        .prefetch_related("findings")
        .order_by("timestamp", "pk")
    )
    total = queryset.count()
    if total <= 100:
        return list(queryset), total

    terms = [
        term
        for term in re.findall(r"[\w.@:-]{3,}", question.lower())
        if         term
        not in {
            "what",
            "which",
            "that",
            "this",
            "from",
            "with",
            "were",
            "first",
            "timeline",
        }
    ][:8]
    query = Q()
    for term in terms:
        query |= (
            Q(account_key__icontains=term)
            | Q(username__icontains=term)
            | Q(user_id__icontains=term)
            | Q(source_ip__icontains=term)
            | Q(message__icontains=term)
            | Q(target_user__icontains=term)
            | Q(action__icontains=term)
            | Q(status__icontains=term)
        )
    matched = list(queryset.filter(query)[:40]) if terms else []
    initial = list(queryset[:5])
    final = list(queryset.order_by("-timestamp", "-pk")[:5])
    combined = {event.pk: event for event in [*matched, *initial, *final]}
    return sorted(
        combined.values(),
        key=lambda event: (event.timestamp, event.pk),
    ), total


def _source_ref(source_type, record_id, title, **extra):
    return {
        "type": source_type,
        "record_id": str(record_id),
        "title": title,
        **extra,
    }


def build_investigation_context(case, question, max_chars):
    findings = list(
        case.findings.prefetch_related("events")
        .annotate(
            severity_rank=Case(
                When(severity="Critical", then=3),
                When(severity="High", then=2),
                When(severity="Medium", then=1),
                default=0,
                output_field=IntegerField(),
            )
        )
        .order_by(
            "-severity_rank",
            "first_seen",
        )[:50]
    )
    events, event_count = _matching_events(case, question)
    logs = list(case.log_files.select_related("evidence").order_by("uploaded_at"))
    evidence_items = list(case.evidence.order_by("uploaded_at")[:50])
    checklist = list(case.checklist_items.order_by("position"))
    finding_counts = {
        severity: case.findings.filter(severity=severity).count()
        for severity in ("Critical", "High", "Medium")
    }
    checked = {
        "investigation": {
            "id": case.pk,
            "title": case.title,
            "description": case.description,
            "conclusion": case.conclusion,
            "created_at": case.created_at.isoformat(),
            "last_analyzed_at": (
                case.last_analyzed_at.isoformat()
                if case.last_analyzed_at
                else None
            ),
            "analysis_notes": case.analysis_notes,
        },
        "counts": {
            "log_files": len(logs),
            "events": event_count,
            "rejected_records": RejectedRecord.objects.filter(
                log_file__investigation=case
            ).count(),
            "findings": sum(finding_counts.values()),
            "findings_by_severity": finding_counts,
            "evidence_items": case.evidence.count(),
            "checklist_completed": sum(
                item.status == "completed" for item in checklist
            ),
            "checklist_total": len(checklist),
        },
        "log_files": [
            {
                "source": f"log:{log.pk}",
                "filename": log.evidence.original_filename,
                "format": log.format,
                "uploaded_at": log.uploaded_at.isoformat(),
                "total_records": log.total_records,
                "valid_records": log.valid_records,
                "rejected_records": log.rejected_records,
                "warnings": log.warnings,
            }
            for log in logs
        ],
        "findings": [
            {
                "source": f"finding:{finding.pk}",
                "id": finding.pk,
                "rule_id": finding.rule_id,
                "title": finding.title,
                "severity": finding.severity,
                "explanation": finding.explanation,
                "account": finding.account_key,
                "source_ip": finding.source_ip,
                "first_seen": finding.first_seen.isoformat(),
                "last_seen": finding.last_seen.isoformat(),
                "event_ids": list(
                    finding.events.order_by("timestamp").values_list(
                        "id",
                        flat=True,
                    )
                ),
            }
            for finding in findings
        ],
        "events": [_event_dict(event) for event in events],
        "evidence": [
            {
                "source": f"evidence:{item.pk}",
                "id": item.pk,
                "filename": item.original_filename,
                "category": item.category,
                "description": item.description,
                "size_bytes": item.size_bytes,
                "sha256_original": item.sha256_original,
                "verification_status": item.last_verification_result,
                "last_verified_at": (
                    item.last_verified_at.isoformat()
                    if item.last_verified_at
                    else None
                ),
                "uploaded_at": item.uploaded_at.isoformat(),
            }
            for item in evidence_items
        ],
        "custody": [
            {
                "source": f"custody:{entry.pk}",
                "evidence_id": entry.evidence_id,
                "action": entry.action,
                "actor": entry.actor,
                "timestamp": entry.timestamp.isoformat(),
                "notes": entry.notes,
                "hash_at_action": entry.hash_at_action,
            }
            for entry in CustodyEntry.objects.filter(
                evidence__investigation=case
            ).order_by("-timestamp")[:50]
        ],
        "checklist": [
            {
                "source": f"checklist:{item.pk}",
                "id": item.pk,
                "title": item.title,
                "status": item.status,
                "completed_at": (
                    item.completed_at.isoformat() if item.completed_at else None
                ),
                "completed_by": item.completed_by,
                "notes": item.notes,
            }
            for item in checklist
        ],
        "rejected_records": [
            {
                "source": f"rejected:{record.pk}",
                "log_file_id": record.log_file_id,
                "record_number": record.record_number,
                "reason": record.reason,
            }
            for record in RejectedRecord.objects.filter(
                log_file__investigation=case
            ).order_by("log_file_id", "record_number")[:20]
        ],
    }
    def bound_value(value, string_limit):
        if isinstance(value, str) and len(value) > string_limit:
            return value[:string_limit] + " [truncated]"
        if isinstance(value, list):
            return [bound_value(item, string_limit) for item in value[:100]]
        if isinstance(value, dict):
            return {
                key: bound_value(item, string_limit)
                for key, item in value.items()
            }
        return value

    max_chars = max(1000, max_chars)
    checked = bound_value(checked, max(500, min(3000, max_chars // 3)))
    list_groups = (
        "events",
        "findings",
        "evidence",
        "custody",
        "rejected_records",
        "log_files",
        "checklist",
    )
    serialized = json.dumps(checked, ensure_ascii=False, default=str)
    if len(serialized) > max_chars:
        checked["context_note"] = (
            "Some lists or long text fields are capped for this response; "
            "use the exact counts above and state when details are omitted."
        )
        while len(serialized) > max_chars and any(
            checked[group] for group in list_groups
        ):
            for group in list_groups:
                if checked[group]:
                    checked[group].pop()
                    break
            serialized = json.dumps(checked, ensure_ascii=False, default=str)
    if len(serialized) > max_chars:
        checked = {
            "investigation": {
                "id": checked["investigation"]["id"],
                "title": checked["investigation"]["title"][:300],
            },
            "counts": checked["counts"],
            "context_note": (
                "Detailed context exceeded the response limit. Use the "
                "structured counts and request a narrower question."
            ),
        }
        serialized = json.dumps(checked, ensure_ascii=False, default=str)
    return serialized, checked


def investigation_sources(checked):
    sources = []
    for group in (
        "log_files",
        "findings",
        "events",
        "evidence",
        "custody",
        "checklist",
        "rejected_records",
    ):
        for record in checked.get(group, []):
            source = record.get("source")
            if not source:
                continue
            source_type, _, record_id = source.partition(":")
            title = (
                record.get("title")
                or record.get("filename")
                or record.get("action")
                or record.get("reason")
                or f"{source_type.title()} {record_id}"
            )
            sources.append(
                _source_ref(
                    source_type,
                    record_id,
                    str(title),
                    scope="investigation",
                )
            )
    sources.insert(
        0,
        _source_ref(
            "investigation",
            checked["investigation"]["id"],
            checked["investigation"]["title"],
            scope="investigation",
        ),
    )
    return sources
