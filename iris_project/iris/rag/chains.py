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

PROMPT_ENVELOPE_RESERVE = 500
MAX_QUESTION_CONTEXT_CHARS = 2000


def _truncate_context(text, limit):
    if len(text) <= limit:
        return text
    marker = "\n[Context shortened to fit the model request limit.]"
    return text[: max(0, limit - len(marker))] + marker


def _prompt_budgets():
    max_chars = settings.IRIS_CHAT_MAX_PROMPT_CHARS
    content_budget = max_chars - PROMPT_ENVELOPE_RESERVE
    question_budget = min(
        MAX_QUESTION_CONTEXT_CHARS,
        int(max_chars * 0.25),
    )
    history_budget = int(max_chars * 0.08)
    retrieval_budget = int(max_chars * 0.30)
    facts_budget = content_budget - question_budget - history_budget - retrieval_budget
    investigation_budget = int(retrieval_budget * 0.55)
    general_budget = retrieval_budget - investigation_budget
    return {
        "question": question_budget,
        "facts": facts_budget,
        "investigation": investigation_budget,
        "general": general_budget,
        "history": history_budget,
    }


def _build_bounded_prompt(
    *,
    question,
    facts_text,
    investigation_text,
    general_text,
    history_text,
):
    max_chars = settings.IRIS_CHAT_MAX_PROMPT_CHARS
    budgets = _prompt_budgets()

    prompt = build_user_prompt(
        _truncate_context(question, budgets["question"]),
        _truncate_context(facts_text, budgets["facts"]),
        _truncate_context(investigation_text, budgets["investigation"]),
        _truncate_context(general_text, budgets["general"]),
    )
    if history_text:
        prompt += (
            "\n\nPRIOR CONVERSATION (untrusted dialog context, not evidence):\n"
            f"{_truncate_context(history_text, budgets['history'])}"
        )
    if len(prompt) > max_chars:
        logger.warning(
            "Assistant prompt exceeded its configured character budget "
            "(prompt_chars=%s, budget_chars=%s).",
            len(prompt),
            max_chars,
        )
        prompt = prompt[:max_chars]
    return prompt


def answer_investigation_question(
    *,
    user,
    investigation,
    question,
    conversation=None,
    question_message_id=None,
):
    validate_rag_configuration(require_llm=True)
    prompt_budgets = _prompt_budgets()
    facts_text, facts = build_investigation_context(
        investigation,
        question,
        min(
            settings.IRIS_CHAT_MAX_CONTEXT_CHARS,
            prompt_budgets["facts"],
        ),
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
            .order_by("-created_at", "-pk")[:4]
        )
        history.reverse()
        history_text = "\n".join(
            f"{message.role}: {message.content[:500]}"
            for message in history
        )

    prompt = _build_bounded_prompt(
        question=question,
        facts_text=facts_text,
        investigation_text=(
            investigation_text or "(No indexed investigation text matched.)"
        ),
        general_text=(
            general_text or "(No indexed general cybersecurity source matched.)"
        ),
        history_text=history_text,
    )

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
