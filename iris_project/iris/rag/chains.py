import logging

from django.conf import settings
from django.db.models import Q

from iris.models import RAGChunk

from .embeddings import embed_texts
from .exceptions import RAGConfigurationError
from .investigation_context import (
    build_investigation_context,
    investigation_sources,
)
from .llm import generate_answer
from .prompts import build_user_prompt
from .retriever import format_chunks, retrieve_separately
from .config import validate_rag_configuration


logger = logging.getLogger(__name__)


def answer_investigation_question(
    *,
    user,
    investigation,
    question,
    conversation=None,
    question_message_id=None,
):
    validate_rag_configuration(require_llm=True)
    facts_text, facts = build_investigation_context(
        investigation,
        question,
        settings.IRIS_CHAT_MAX_CONTEXT_CHARS,
    )
    has_indexed_sources = RAGChunk.objects.filter(
        Q(
            document__user=user,
            document__investigation=investigation,
            document__ingestion_status__in=[
                "indexed",
                "partial",
                "unsupported",
            ],
        )
        | Q(
            document__user__isnull=True,
            document__investigation__isnull=True,
            document__source_type="general",
            document__ingestion_status__in=[
                "indexed",
                "partial",
                "unsupported",
            ],
        )
    ).exists()

    investigation_text = ""
    general_text = ""
    investigation_chunk_sources = []
    general_chunk_sources = []
    if has_indexed_sources:
        query_vector = embed_texts([question])[0]
        investigation_chunks, general_chunks = retrieve_separately(
            query_vector,
            user=user,
            investigation=investigation,
        )
        investigation_text, investigation_chunk_sources = format_chunks(
            investigation_chunks
        )
        general_text, general_chunk_sources = format_chunks(general_chunks)

    history_text = ""
    if conversation is not None:
        history = list(
            conversation.messages.exclude(pk=question_message_id)
            .order_by("-created_at", "-pk")[:8]
        )
        history.reverse()
        history_text = "\n".join(
            f"{message.role}: {message.content[:1000]}"
            for message in history
        )

    prompt = build_user_prompt(
        question,
        facts_text,
        investigation_text or "(No indexed investigation text matched.)",
        general_text or "(No indexed general cybersecurity source matched.)",
    )
    if history_text:
        prompt += (
            "\n\nPRIOR CONVERSATION (untrusted dialog context, not evidence):\n"
            f"{history_text}"
        )
    if len(prompt) > settings.IRIS_CHAT_MAX_CONTEXT_CHARS * 2:
        prompt = prompt[: settings.IRIS_CHAT_MAX_CONTEXT_CHARS * 2]

    answer, model_name = generate_answer(prompt)
    if model_name != settings.GROQ_MODEL:
        logger.info("Investigation assistant used configured fallback model.")
    sources = investigation_sources(facts)
    sources.extend(investigation_chunk_sources)
    sources.extend(general_chunk_sources)
    deduplicated = []
    seen = set()
    for source in sources:
        key = (source.get("type"), source.get("record_id"), source.get("url"))
        if key not in seen:
            seen.add(key)
            deduplicated.append(source)
    has_investigation_sources = any(
        source.get("scope") == "investigation" for source in deduplicated
    )
    has_general_sources = any(
        source.get("scope") == "general" for source in deduplicated
    )
    source_type = (
        "both"
        if has_investigation_sources and has_general_sources
        else "general" if has_general_sources else "investigation"
    )
    return {
        "answer": answer,
        "sources": deduplicated[:50],
        "source_type": source_type,
        "model": model_name,
    }
