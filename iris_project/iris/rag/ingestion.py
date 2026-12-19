import hashlib
import json
import logging
from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from iris.models import (
    ChecklistItem,
    CustodyEntry,
    Event,
    EvidenceItem,
    Finding,
    LogFile,
    RAGChunk,
    RAGDocument,
    RejectedRecord,
)

from .chunking import split_text
from .config import embedding_model_version, validate_rag_configuration
from .document_loaders import extract_evidence_text
from .embeddings import embed_texts
from .exceptions import RAGIndexingError, RAGProviderError
from .general_sources import GENERAL_SOURCES


logger = logging.getLogger(__name__)
SOURCE_CHAR_LIMIT = 250_000


def _hash_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _source_record(source_type, source_id, title, text, **metadata):
    return {
        "source_type": source_type,
        "source_record_id": str(source_id),
        "title": title[:255],
        "text": text,
        "content_hash": _hash_text(text),
        **metadata,
    }


def _investigation_sources(
    case,
    *,
    target_key=None,
):
    def is_target(source_type, source_record_id):
        return target_key is None or target_key == (
            source_type,
            str(source_record_id),
        )

    sources = []
    if is_target("investigation", case.pk):
        overview_text = (
            f"Investigation: {case.title}\n"
            f"Description: {case.description}\n"
            f"Conclusion: {case.conclusion}\n"
            f"Analysis notes: {json.dumps(case.analysis_notes, ensure_ascii=False)}"
        )
        sources.append(
            _source_record(
                "investigation",
                case.pk,
                case.title,
                overview_text,
            )
        )

    for log_file in case.log_files.select_related("evidence").order_by("pk"):
        if not is_target("log_file", log_file.pk):
            continue
        parts = [
            f"Log file: {log_file.evidence.original_filename}",
            f"Format: {log_file.format}",
            f"Record totals: {log_file.total_records} total, "
            f"{log_file.valid_records} valid, {log_file.rejected_records} rejected.",
            f"Validation warnings: {json.dumps(log_file.warnings, ensure_ascii=False)}",
        ]
        used = sum(len(part) for part in parts)
        events = Event.objects.filter(log_file=log_file).order_by("record_number")
        for event in events.iterator(chunk_size=500):
            line = json.dumps(
                {
                    "event_id": event.pk,
                    "record_number": event.record_number,
                    "timestamp": event.timestamp.isoformat(),
                    "event_type": event.event_type,
                    "action": event.action,
                    "status": event.status,
                    "account": event.account_key,
                    "source_ip": str(event.source_ip) if event.source_ip else None,
                    "device_id": event.device_id,
                    "target_user": event.target_user,
                    "role_change": [event.old_role, event.new_role],
                    "message": event.message,
                },
                ensure_ascii=False,
            )
            if used + len(line) > SOURCE_CHAR_LIMIT:
                parts.append(
                    "Additional parsed events are omitted from this semantic "
                    "index. Exact counts and targeted event lookups use the "
                    "structured investigation database."
                )
                break
            parts.append(line)
            used += len(line)
        for rejected in RejectedRecord.objects.filter(
            log_file=log_file
        ).order_by("record_number")[:100]:
            line = (
                f"Rejected record {rejected.record_number}: {rejected.reason}"
            )
            if used + len(line) > SOURCE_CHAR_LIMIT:
                break
            parts.append(line)
            used += len(line)
        sources.append(
            _source_record(
                "log_file",
                log_file.pk,
                log_file.evidence.original_filename,
                "\n".join(parts),
                original_filename=log_file.evidence.original_filename,
            )
        )

    for finding in case.findings.prefetch_related("events").order_by("pk"):
        if not is_target("finding", finding.pk):
            continue
        event_ids = list(
            finding.events.order_by("timestamp").values_list("pk", flat=True)
        )
        text = (
            f"Finding {finding.pk}: {finding.title}\n"
            f"Rule: {finding.rule_id}\nSeverity: {finding.severity}\n"
            f"Explanation: {finding.explanation}\n"
            f"Account: {finding.account_key}\nSource IP: {finding.source_ip}\n"
            f"Time range: {finding.first_seen.isoformat()} through "
            f"{finding.last_seen.isoformat()}\nContributing event IDs: "
            f"{', '.join(map(str, event_ids))}"
        )
        sources.append(
            _source_record("finding", finding.pk, finding.title, text)
        )

    for evidence in case.evidence.order_by("pk"):
        if not is_target("evidence", evidence.pk):
            continue
        custody = list(
            CustodyEntry.objects.filter(evidence=evidence)
            .order_by("timestamp")
            .values(
                "action",
                "actor",
                "timestamp",
                "notes",
                "hash_at_action",
            )
        )
        metadata = (
            f"Evidence file: {evidence.original_filename}\n"
            f"Category: {evidence.category}\n"
            f"Description: {evidence.description}\n"
            f"Size in bytes: {evidence.size_bytes}\n"
            f"Original SHA-256: {evidence.sha256_original}\n"
            f"Verification status: {evidence.last_verification_result}\n"
            f"Last verified at: {evidence.last_verified_at}\n"
            f"Custody history: {json.dumps(custody, ensure_ascii=False, default=str)}"
        )
        extracted_text, extraction_error = extract_evidence_text(evidence)
        if extracted_text:
            text = f"{metadata}\nExtracted evidence text:\n{extracted_text}"
            status = "indexed"
        else:
            text = (
                f"{metadata}\nEvidence content extraction status: "
                f"{extraction_error or 'metadata_only'}."
            )
            status = "unsupported"
        sources.append(
            _source_record(
                "evidence",
                evidence.pk,
                evidence.original_filename,
                text,
                original_filename=evidence.original_filename,
                initial_status=status,
            )
        )

    checklist_key = f"{case.pk}:checklist"
    if is_target("checklist", checklist_key):
        checklist = list(
            ChecklistItem.objects.filter(investigation=case)
            .order_by("position")
            .values(
                "position",
                "title",
                "status",
                "completed_at",
                "completed_by",
                "notes",
            )
        )
        sources.append(
            _source_record(
                "checklist",
                checklist_key,
                "Containment checklist",
                "Containment checklist:\n"
                + json.dumps(checklist, ensure_ascii=False, default=str),
                section="Containment checklist",
            )
        )
    return sources


def _investigation_source_specs(case):
    specs = [("investigation", str(case.pk), case.title, "")]
    specs.extend(
        (
            "log_file",
            str(source_id),
            filename,
            filename,
        )
        for source_id, filename in case.log_files.values_list(
            "pk",
            "evidence__original_filename",
        )
    )
    specs.extend(
        ("finding", str(source_id), title, "")
        for source_id, title in case.findings.values_list("pk", "title")
    )
    specs.extend(
        ("evidence", str(source_id), filename, filename)
        for source_id, filename in case.evidence.values_list(
            "pk",
            "original_filename",
        )
    )
    specs.append(
        ("checklist", f"{case.pk}:checklist", "Containment checklist", "")
    )
    return specs


def register_pending_document(
    investigation,
    source_type,
    source_record_id,
    title,
    content_hash,
    original_filename="",
):
    document, created = RAGDocument.objects.get_or_create(
        investigation=investigation,
        source_type=source_type,
        source_record_id=str(source_record_id),
        defaults={
            "user": investigation.owner,
            "title": title[:255],
            "original_filename": original_filename[:255],
            "content_hash": content_hash,
            "embedding_model": embedding_model_version(),
            "ingestion_status": "pending",
        },
    )
    if not created and document.content_hash != content_hash:
        document.title = title[:255]
        document.original_filename = original_filename[:255]
        document.content_hash = content_hash
        document.embedding_model = embedding_model_version()
        document.ingestion_status = "pending"
        document.error_code = ""
        document.save(
            update_fields=[
                "title",
                "original_filename",
                "content_hash",
                "embedding_model",
                "ingestion_status",
                "error_code",
                "updated_at",
            ]
        )
        document.chunks.all().delete()
    return document


def _sync_catalog(case, user, *, incremental=False):
    if case.owner_id != user.pk:
        raise RAGIndexingError("Investigation access is not authorized.")
    active_keys = {
        ("investigation", str(case.pk)),
        *(
            ("log_file", str(source_id))
            for source_id in case.log_files.values_list("pk", flat=True)
        ),
        *(
            ("finding", str(source_id))
            for source_id in case.findings.values_list("pk", flat=True)
        ),
        *(
            ("evidence", str(source_id))
            for source_id in case.evidence.values_list("pk", flat=True)
        ),
        ("checklist", f"{case.pk}:checklist"),
    }
    stale_document_ids = [
        document_id
        for document_id, source_type, source_record_id in RAGDocument.objects.filter(
            user=user,
            investigation=case,
        ).values_list("pk", "source_type", "source_record_id")
        if (source_type, source_record_id) not in active_keys
    ]
    if stale_document_ids:
        RAGDocument.objects.filter(pk__in=stale_document_ids).delete()
    if incremental:
        for source_type, source_record_id, title, filename in (
            _investigation_source_specs(case)
        ):
            document, created = RAGDocument.objects.get_or_create(
                user=user,
                investigation=case,
                source_type=source_type,
                source_record_id=source_record_id,
                defaults={
                    "title": title[:255],
                    "original_filename": filename[:255],
                    "content_hash": _hash_text(
                        f"pending:{source_type}:{source_record_id}"
                    ),
                    "embedding_model": embedding_model_version(),
                    "ingestion_status": "pending",
                },
            )
            if (
                not created
                and document.embedding_model != embedding_model_version()
                and document.ingestion_status not in {"pending", "failed"}
            ):
                document.ingestion_status = "pending"
                document.error_code = ""
                document.save(
                    update_fields=[
                        "ingestion_status",
                        "error_code",
                        "updated_at",
                    ]
                )
        candidate = (
            RAGDocument.objects.filter(user=user, investigation=case)
            .filter(
                Q(ingestion_status__in=["pending", "failed"])
                | Q(
                    ingestion_status="partial",
                    error_code="indexing_in_progress",
                )
            )
            .order_by("pk")
            .first()
        )
        if candidate is None:
            return []
        records = _investigation_sources(
            case,
            target_key=(
                candidate.source_type,
                candidate.source_record_id,
            ),
        )
    else:
        records = _investigation_sources(case)
    for record in records:
        document = register_pending_document(
            case,
            record["source_type"],
            record["source_record_id"],
            record["title"],
            record["content_hash"],
            record.get("original_filename", ""),
        )
        if "section" in record:
            document.section = record["section"][:255]
            document.save(update_fields=["section", "updated_at"])
    return records


def _index_record(case, user, record, *, batch_size=None):
    document = RAGDocument.objects.get(
        user=user,
        investigation=case,
        source_type=record["source_type"],
        source_record_id=record["source_record_id"],
    )
    model_name = embedding_model_version()
    initial_status = record.get("initial_status", "indexed")
    if (
        document.content_hash == record["content_hash"]
        and document.embedding_model == model_name
        and document.ingestion_status in {"indexed", "unsupported"}
        and document.chunks.exists()
    ):
        return "unchanged"

    chunks = split_text(
        record["text"],
        settings.RAG_CHUNK_SIZE,
        settings.RAG_CHUNK_OVERLAP,
    )
    max_chunks = settings.RAG_MAX_CHUNKS_PER_DOCUMENT
    was_truncated = len(chunks) > max_chunks
    chunks = chunks[:max_chunks]
    if not chunks:
        document.ingestion_status = "unsupported"
        document.error_code = "no_extractable_text"
        document.save(
            update_fields=["ingestion_status", "error_code", "updated_at"]
        )
        return "unsupported"

    can_resume = (
        document.content_hash == record["content_hash"]
        and document.embedding_model == model_name
        and document.ingestion_status in {"partial", "failed"}
    )
    start_index = document.chunks.count() if can_resume else 0
    end_index = (
        len(chunks)
        if batch_size is None
        else min(start_index + batch_size, len(chunks))
    )
    selected_chunks = chunks[start_index:end_index]
    try:
        vectors = embed_texts(selected_chunks)
    except RAGProviderError:
        document.ingestion_status = "failed"
        document.error_code = "embedding_provider_error"
        document.save(
            update_fields=["ingestion_status", "error_code", "updated_at"]
        )
        raise

    created_at = timezone.now().isoformat()
    rag_chunks = []
    for index, (chunk, vector) in enumerate(
        zip(selected_chunks, vectors, strict=True),
        start=start_index,
    ):
        metadata = {
            "user_id": user.pk,
            "investigation_id": case.pk,
            "source_type": record["source_type"],
            "source_record_id": record["source_record_id"],
            "document_id": document.pk,
            "filename": record.get("original_filename", ""),
            "chunk_index": index,
            "content_hash": record["content_hash"],
            "embedding_model": model_name,
            "created_at": created_at,
        }
        rag_chunks.append(
            RAGChunk(
                document=document,
                chunk_index=index,
                content=chunk,
                embedding=vector,
                embedding_model=model_name,
                metadata=metadata,
            )
        )

    with transaction.atomic():
        if not can_resume:
            document.chunks.all().delete()
        RAGChunk.objects.bulk_create(rag_chunks, batch_size=100)
        document.content_hash = record["content_hash"]
        document.embedding_model = model_name
        has_more_batches = end_index < len(chunks)
        if has_more_batches:
            document.ingestion_status = "partial"
            document.error_code = "indexing_in_progress"
        elif initial_status == "unsupported":
            document.ingestion_status = "unsupported"
            document.error_code = "metadata_only"
        elif was_truncated:
            document.ingestion_status = "partial"
            document.error_code = "chunk_limit_reached"
        else:
            document.ingestion_status = "indexed"
            document.error_code = ""
        document.save(
            update_fields=[
                "content_hash",
                "embedding_model",
                "ingestion_status",
                "error_code",
                "updated_at",
            ]
        )
    return document.ingestion_status


def index_next_investigation_source(case, user):
    validate_rag_configuration()
    records = _sync_catalog(case, user, incremental=True)
    record_by_key = {
        (record["source_type"], record["source_record_id"]): record
        for record in records
    }
    candidates = (
        RAGDocument.objects.filter(user=user, investigation=case)
        .filter(
            Q(ingestion_status__in=["pending", "failed"])
            | Q(
                ingestion_status="partial",
                error_code="indexing_in_progress",
            )
        )
        .order_by("pk")
    )
    document = candidates.first()

    def get_status_counts():
        return {
            status: count
            for status, count in RAGDocument.objects.filter(
                user=user,
                investigation=case,
            )
            .values_list("ingestion_status")
            .annotate(count=Count("pk"))
        }

    if document is None:
        return {
            "status": "complete",
            "indexed": 0,
            "remaining": 0,
            "counts": get_status_counts(),
            "document_title": "",
        }
    record = record_by_key.get(
        (document.source_type, document.source_record_id)
    )
    if record is None:
        document.ingestion_status = "failed"
        document.error_code = "source_record_missing"
        document.save(update_fields=["ingestion_status", "error_code", "updated_at"])
        raise RAGIndexingError(
            "A source record no longer exists; the index entry was marked failed."
        )
    result = _index_record(
        case,
        user,
        record,
        batch_size=settings.RAG_CHUNKS_PER_REQUEST,
    )
    document.refresh_from_db(fields=["ingestion_status", "error_code"])
    remaining = (
        RAGDocument.objects.filter(user=user, investigation=case)
        .filter(
            Q(ingestion_status__in=["pending", "failed"])
            | Q(
                ingestion_status="partial",
                error_code="indexing_in_progress",
            )
        )
        .count()
    )
    return {
        "status": result,
        "indexed": int(result in {"indexed", "partial", "unsupported"}),
        "remaining": remaining,
        "counts": get_status_counts(),
        "document_title": document.title,
        "error_code": document.error_code,
    }


def index_investigation(case, user):
    validate_rag_configuration()
    records = _sync_catalog(case, user)
    indexed = 0
    for record in records:
        result = _index_record(case, user, record)
        indexed += int(result in {"indexed", "partial", "unsupported"})
    return indexed


def index_general_knowledge():
    validate_rag_configuration()
    indexed = 0
    for source in GENERAL_SOURCES:
        record = _source_record(
            "general",
            source["id"],
            source["title"],
            source["text"],
            source_url=source["url"],
            publisher=source["publisher"],
            section=source["section"],
        )
        document, created = RAGDocument.objects.get_or_create(
            investigation=None,
            source_type="general",
            source_record_id=source["id"],
            defaults={
                "user": None,
                "title": source["title"],
                "source_url": source["url"],
                "publisher": source["publisher"],
                "section": source["section"],
                "content_hash": record["content_hash"],
                "embedding_model": embedding_model_version(),
                "ingestion_status": "pending",
            },
        )
        if not created:
            changed = (
                document.content_hash != record["content_hash"]
                or document.embedding_model != embedding_model_version()
            )
            document.title = source["title"]
            document.source_url = source["url"]
            document.publisher = source["publisher"]
            document.section = source["section"]
            if changed:
                document.content_hash = record["content_hash"]
                document.embedding_model = embedding_model_version()
                document.ingestion_status = "pending"
                document.error_code = ""
            document.save()
        document_record = {
            **record,
            "source_type": "general",
        }
        if _index_general_document(document, document_record):
            indexed += 1
    return indexed


def _index_general_document(document, record):
    if (
        document.content_hash == record["content_hash"]
        and document.embedding_model == embedding_model_version()
        and document.ingestion_status == "indexed"
        and document.chunks.exists()
    ):
        return False
    chunks = split_text(
        record["text"],
        settings.RAG_CHUNK_SIZE,
        settings.RAG_CHUNK_OVERLAP,
    )[: settings.RAG_MAX_CHUNKS_PER_DOCUMENT]
    try:
        vectors = embed_texts(chunks)
    except RAGProviderError:
        document.ingestion_status = "failed"
        document.error_code = "embedding_provider_error"
        document.save(update_fields=["ingestion_status", "error_code", "updated_at"])
        raise
    rag_chunks = [
        RAGChunk(
            document=document,
            chunk_index=index,
            content=chunk,
            embedding=vector,
            embedding_model=embedding_model_version(),
            metadata={
                "user_id": None,
                "investigation_id": None,
                "source_type": "general",
                "source_record_id": document.source_record_id,
                "document_id": document.pk,
                "filename": "",
                "chunk_index": index,
                "content_hash": record["content_hash"],
                "embedding_model": embedding_model_version(),
                "created_at": timezone.now().isoformat(),
                "source_url": document.source_url,
                "publisher": document.publisher,
                "section": document.section,
            },
        )
        for index, (chunk, vector) in enumerate(
            zip(chunks, vectors, strict=True)
        )
    ]
    with transaction.atomic():
        document.chunks.all().delete()
        RAGChunk.objects.bulk_create(rag_chunks, batch_size=100)
        document.ingestion_status = "indexed"
        document.error_code = ""
        document.save(
            update_fields=[
                "content_hash",
                "embedding_model",
                "ingestion_status",
                "error_code",
                "updated_at",
            ]
        )
    return True
