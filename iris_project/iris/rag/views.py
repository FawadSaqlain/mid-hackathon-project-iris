import json
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from iris.models import ChatConversation, ChatMessage, RAGDocument

from .chains import answer_investigation_question
from .exceptions import (
    RAGConfigurationError,
    RAGIndexingError,
    RAGProviderError,
)
from .ingestion import index_next_investigation_source
from .security import get_owned_conversation, get_owned_investigation


logger = logging.getLogger(__name__)


def _source_url(case_id, source):
    source_type = source.get("type")
    record_id = source.get("record_id")
    try:
        numeric_id = int(record_id)
    except (TypeError, ValueError):
        numeric_id = None
    if source_type == "finding" and numeric_id:
        return reverse(
            "finding_detail",
            kwargs={"case_id": case_id, "finding_id": numeric_id},
        )
    if source_type == "event" and numeric_id:
        return reverse(
            "event_detail",
            kwargs={"case_id": case_id, "event_id": numeric_id},
        )
    if source_type == "evidence" and numeric_id:
        return reverse(
            "evidence_detail",
            kwargs={"case_id": case_id, "evidence_id": numeric_id},
        )
    if source_type in {"log", "log_file"}:
        return reverse("logs", kwargs={"case_id": case_id})
    if source_type == "checklist":
        return reverse("checklist", kwargs={"case_id": case_id})
    if source_type == "investigation":
        return reverse("overview", kwargs={"case_id": case_id})
    return source.get("url") or ""


@login_required
@never_cache
def assistant_page(request, case_id):
    investigation = get_owned_investigation(request.user, case_id)
    conversations = list(
        ChatConversation.objects.filter(
            user=request.user,
            investigation=investigation,
        ).annotate(message_count=Count("messages"))[:20]
    )
    default_title_ids = [
        item.pk for item in conversations if item.title == "New conversation"
    ]
    if default_title_ids:
        first_messages = (
            ChatMessage.objects.filter(
                conversation_id__in=default_title_ids,
                role="user",
            )
            .order_by("conversation_id", "created_at", "pk")
            .values("conversation_id", "content")
        )
        titles = {}
        for message in first_messages:
            titles.setdefault(
                message["conversation_id"],
                _conversation_title(message["content"]),
            )
        for item in conversations:
            if item.pk in titles:
                item.title = titles[item.pk]

    selected_id = request.GET.get("conversation")
    selected = None
    if selected_id:
        selected = get_owned_conversation(
            request.user,
            investigation,
            selected_id,
        )
    elif conversations:
        selected = conversations[0]

    messages_for_page = []
    if selected is not None:
        for item in selected.messages.order_by("created_at", "pk")[:100]:
            sources = item.sources if isinstance(item.sources, list) else []
            messages_for_page.append(
                {
                    "role": item.role,
                    "content": item.content,
                    "created_at": item.created_at.isoformat(),
                    "sources": [
                        {
                            **source,
                            "href": _source_url(case_id, source),
                        }
                        for source in sources
                        if isinstance(source, dict)
                    ],
                }
            )

    document_status = dict(
        RAGDocument.objects.filter(
            user=request.user,
            investigation=investigation,
        )
        .values_list("ingestion_status")
        .annotate(count=Count("pk"))
    )
    general_knowledge_ready = RAGDocument.objects.filter(
        user__isnull=True,
        investigation__isnull=True,
        source_type="general",
        ingestion_status="indexed",
    ).exists()
    return render(
        request,
        "iris/assistant.html",
        {
            "case": investigation,
            "conversations": conversations,
            "selected_conversation": selected,
            "conversation_messages": messages_for_page,
            "document_status": document_status,
            "general_knowledge_ready": general_knowledge_ready,
            "rag_enabled": settings.RAG_ENABLED,
            "max_message_chars": settings.IRIS_CHAT_MAX_MESSAGE_CHARS,
        },
    )


@require_POST
@login_required
def new_conversation(request, case_id):
    investigation = get_owned_investigation(request.user, case_id)
    conversation = ChatConversation.objects.create(
        user=request.user,
        investigation=investigation,
    )
    return redirect(
        f"{reverse('assistant', kwargs={'case_id': case_id})}"
        f"?conversation={conversation.pk}"
    )


def _json_error(message, status):
    return JsonResponse({"error": message}, status=status)


def _conversation_title(message):
    title = " ".join(message.split())
    if len(title) > 120:
        title = f"{title[:117].rstrip()}..."
    return title


def _conversation_payload(conversation):
    return {
        "conversation_id": conversation.pk,
        "conversation_title": conversation.title,
        "message_count": conversation.messages.count(),
    }


@require_POST
def chat_api(request, case_id):
    if not request.user.is_authenticated:
        return _json_error("Authentication is required.", 401)
    investigation = get_owned_investigation(request.user, case_id)
    if request.content_type != "application/json":
        return _json_error("Send a JSON request.", 415)
    try:
        if len(request.body) > settings.IRIS_CHAT_MAX_MESSAGE_CHARS * 6 + 1024:
            return _json_error("The request is too large.", 413)
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _json_error("The request body is not valid JSON.", 400)
    if not isinstance(payload, dict):
        return _json_error("The request body must be an object.", 400)
    question = payload.get("message")
    if not isinstance(question, str):
        return _json_error("Enter a question.", 400)
    question = question.strip()
    if not question or len(question) > settings.IRIS_CHAT_MAX_MESSAGE_CHARS:
        return _json_error(
            f"Enter a message between 1 and "
            f"{settings.IRIS_CHAT_MAX_MESSAGE_CHARS} characters.",
            400,
        )

    conversation_id = payload.get("conversation_id")
    if conversation_id in (None, ""):
        conversation = None
    else:
        try:
            conversation_id = int(conversation_id)
        except (ValueError, TypeError):
            return _json_error("The conversation ID is invalid.", 400)
        conversation = get_owned_conversation(
            request.user,
            investigation,
            conversation_id,
        )

    is_new_conversation = conversation is None
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        now = timezone.now()
        recent_questions = ChatMessage.objects.filter(
            conversation__user=request.user,
            role="user",
            created_at__gte=now - timedelta(minutes=1),
        ).count()
        if recent_questions >= 10:
            return _json_error(
                "You have sent several messages recently. Wait a minute and try again.",
                429,
            )
        if is_new_conversation:
            conversation = ChatConversation.objects.create(
                user=request.user,
                investigation=investigation,
                title=_conversation_title(question),
            )
        else:
            has_messages = conversation.messages.exists()
            if not has_messages:
                conversation.title = _conversation_title(question)
                conversation.save(update_fields=["title", "updated_at"])
            elif conversation.title == "New conversation":
                first_message = (
                    conversation.messages.filter(role="user")
                    .order_by("created_at", "pk")
                    .first()
                )
                conversation.title = _conversation_title(
                    first_message.content if first_message else question
                )
                conversation.save(update_fields=["title", "updated_at"])
            else:
                conversation.save(update_fields=["updated_at"])
        question_message = ChatMessage.objects.create(
            conversation=conversation,
            role="user",
            content=question,
        )

    try:
        result = answer_investigation_question(
            user=request.user,
            investigation=investigation,
            question=question,
            conversation=conversation,
            question_message_id=question_message.pk,
        )
    except RAGConfigurationError as exc:
        logger.info("Assistant unavailable because configuration is incomplete.")
        response = JsonResponse(
            {"error": str(exc), **_conversation_payload(conversation)},
            status=503,
        )
        response["X-IRIS-Conversation-ID"] = str(conversation.pk)
        return response
    except RAGProviderError as exc:
        logger.warning(
            "Assistant provider failed (user_id=%s, investigation_id=%s).",
            request.user.pk,
            investigation.pk,
        )
        response = JsonResponse(
            {"error": str(exc), **_conversation_payload(conversation)},
            status=503,
        )
        response["X-IRIS-Conversation-ID"] = str(conversation.pk)
        return response
    except RAGIndexingError:
        logger.warning(
            "Assistant request failed (user_id=%s, investigation_id=%s).",
            request.user.pk,
            investigation.pk,
        )
        response = JsonResponse(
            {
                "error": (
                    "The assistant could not complete this request. Check "
                    "server configuration and try again."
                ),
                **_conversation_payload(conversation),
            },
            status=503,
        )
        response["X-IRIS-Conversation-ID"] = str(conversation.pk)
        return response

    sources = [
        {
            **source,
            "href": _source_url(case_id, source),
        }
        for source in result["sources"]
    ]
    ChatMessage.objects.create(
        conversation=conversation,
        role="assistant",
        content=result["answer"],
        sources=result["sources"],
    )
    conversation_payload = _conversation_payload(conversation)
    return JsonResponse(
        {
            "answer": result["answer"],
            **conversation_payload,
            "source_type": result["source_type"],
            "sources": sources,
        }
    )


@require_POST
def index_next_source(request, case_id):
    if not request.user.is_authenticated:
        return _json_error("Authentication is required.", 401)
    investigation = get_owned_investigation(request.user, case_id)
    try:
        result = index_next_investigation_source(
            investigation,
            request.user,
        )
    except RAGConfigurationError as exc:
        return _json_error(str(exc), 503)
    except (RAGIndexingError, RAGProviderError):
        logger.warning(
            "Assistant indexing failed (user_id=%s, investigation_id=%s).",
            request.user.pk,
            investigation.pk,
        )
        return _json_error(
            "Indexing could not complete. Check the embedding configuration "
            "and server logs, then retry.",
            503,
        )
    if result["status"] == "complete":
        status_text = "All sources that need indexing are complete."
    elif (
        result["status"] == "partial"
        and result.get("error_code") == "chunk_limit_reached"
    ):
        status_text = (
            f"Indexed “{result['document_title']}” up to the configured "
            "per-document limit; some source text was omitted."
        )
    elif result["status"] == "partial":
        status_text = (
            f"Indexed the next batch for “{result['document_title']}”; "
            "that source has more chunks."
        )
    elif result["status"] == "unsupported":
        status_text = (
            f"Processed “{result['document_title']}” as metadata-only; "
            "its content format is not supported for text extraction."
        )
    else:
        status_text = f"Indexed “{result['document_title']}”."
    if result["remaining"]:
        status_text += (
            f" {result['remaining']} source(s) still need work "
            "(pending, failed, or in progress). Click again to continue."
        )
    elif result["status"] != "complete":
        status_text += " No other sources are waiting."
    return JsonResponse(
        {
            **result,
            "message": status_text,
        }
    )
