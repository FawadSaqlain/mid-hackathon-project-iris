import logging

from django.conf import settings
from groq import APIConnectionError, APIError, APIStatusError, APITimeoutError
from langchain_core.exceptions import LangChainException
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from .exceptions import RAGConfigurationError, RAGProviderError
from .prompts import SYSTEM_PROMPT


logger = logging.getLogger(__name__)

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", "{system_prompt}"),
        ("human", "{user_prompt}"),
    ]
)


def _is_retriable_provider_error(exc):
    if isinstance(exc, (APIConnectionError, APITimeoutError)):
        return True
    if isinstance(exc, APIStatusError):
        return exc.status_code in {408, 404, 429} or exc.status_code >= 500
    return False


def generate_answer(user_prompt):
    if not settings.GROQ_API_KEY:
        raise RAGConfigurationError(
            "GROQ_API_KEY is required to generate assistant responses."
        )

    models = [settings.GROQ_MODEL]
    if (
        settings.GROQ_FALLBACK_MODEL
        and settings.GROQ_FALLBACK_MODEL != settings.GROQ_MODEL
    ):
        models.append(settings.GROQ_FALLBACK_MODEL)

    for index, model_name in enumerate(models):
        try:
            model = ChatGroq(
                model=model_name,
                api_key=settings.GROQ_API_KEY,
                temperature=0,
                timeout=settings.IRIS_CHAT_REQUEST_TIMEOUT_SECONDS,
                max_retries=0,
            )
            response = (ANSWER_PROMPT | model).invoke(
                {
                    "system_prompt": SYSTEM_PROMPT,
                    "user_prompt": user_prompt,
                }
            )
        except (APIError, LangChainException, ValueError) as exc:
            if index == 0 and len(models) > 1 and _is_retriable_provider_error(exc):
                status_code = (
                    exc.status_code if isinstance(exc, APIStatusError) else None
                )
                logger.warning(
                    "Groq primary model failed; trying configured fallback "
                    "(error_type=%s, status=%s).",
                    type(exc).__name__,
                    status_code,
                )
                continue
            status_code = (
                exc.status_code if isinstance(exc, APIStatusError) else None
            )
            logger.error(
                "Groq chat request failed (model=%s, error_type=%s, status=%s).",
                model_name,
                type(exc).__name__,
                status_code,
            )
            if status_code == 413:
                raise RAGProviderError(
                    "The investigation context exceeded the model request "
                    "limit. Try a narrower question."
                ) from exc
            raise RAGProviderError(
                "The assistant provider is temporarily unavailable. "
                "Try again shortly."
            ) from exc

        content = response.content
        if isinstance(content, str) and content.strip():
            return content.strip(), model_name
        if isinstance(content, list):
            text = "\n".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            ).strip()
            if text:
                return text, model_name
        raise RAGProviderError(
            "The assistant provider returned an empty response."
        )

    raise RAGProviderError(
        "The assistant provider is temporarily unavailable. Try again shortly."
    )
