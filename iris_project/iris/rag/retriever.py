from django.conf import settings
from pgvector.django import CosineDistance

from iris.models import RAGChunk

from .config import embedding_model_version


def _ranked_chunks(query_vector, *, user, investigation, general=False):
    queryset = RAGChunk.objects.filter(
        document__embedding_model=embedding_model_version(),
        embedding_model=embedding_model_version(),
    )
    if general:
        queryset = queryset.filter(
            document__source_type="general",
            document__user__isnull=True,
            document__investigation__isnull=True,
            document__ingestion_status__in=["indexed", "partial", "unsupported"],
        )
    else:
        queryset = queryset.filter(
            document__user=user,
            document__investigation=investigation,
            document__source_type__in=[
                "investigation",
                "log_file",
                "finding",
                "evidence",
                "checklist",
            ],
            document__ingestion_status__in=["indexed", "partial", "unsupported"],
        )
    return list(
        queryset.select_related("document")
        .annotate(distance=CosineDistance("embedding", query_vector))
        .order_by("distance", "pk")[: settings.RAG_TOP_K]
    )


def retrieve_separately(query_vector, *, user, investigation):
    investigation_chunks = _ranked_chunks(
        query_vector,
        user=user,
        investigation=investigation,
    )
    general_chunks = _ranked_chunks(
        query_vector,
        user=user,
        investigation=None,
        general=True,
    )
    return investigation_chunks, general_chunks


def format_chunks(chunks):
    lines = []
    sources = []
    seen_sources = set()
    for chunk in chunks:
        document = chunk.document
        lines.append(
            f"[Source {document.source_type}:{document.source_record_id}; "
            f"title={document.title}; section={document.section or 'unspecified'}]\n"
            f"{chunk.content}"
        )
        key = (document.source_type, document.source_record_id)
        if key in seen_sources:
            continue
        seen_sources.add(key)
        sources.append(
            {
                "type": document.source_type,
                "scope": "general" if document.source_type == "general" else "investigation",
                "record_id": document.source_record_id,
                "title": document.title,
                "url": document.source_url,
                "publisher": document.publisher,
                "section": document.section,
            }
        )
    return "\n\n".join(lines), sources
