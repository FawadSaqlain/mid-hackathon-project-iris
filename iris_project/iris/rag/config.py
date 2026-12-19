from django.conf import settings

from .exceptions import RAGConfigurationError


EMBEDDING_DIMENSIONS = 384
LOCAL_EMBEDDING_MODEL = "iris-hash-384-v1"


def validate_rag_configuration(*, require_llm=False):
    if not settings.RAG_ENABLED:
        raise RAGConfigurationError(
            "The investigation assistant is disabled. Set RAG_ENABLED=True."
        )
    if settings.RAG_EMBEDDING_PROVIDER not in {"local", "huggingface"}:
        raise RAGConfigurationError(
            "RAG_EMBEDDING_PROVIDER must be 'local' or 'huggingface'."
        )
    if settings.RAG_EMBEDDING_DIMENSIONS != EMBEDDING_DIMENSIONS:
        raise RAGConfigurationError("Embeddings must be 384-dimensional.")
    if (
        settings.RAG_EMBEDDING_PROVIDER == "huggingface"
        and not settings.HF_TOKEN
    ):
        raise RAGConfigurationError(
            "HF_TOKEN is required for the configured hosted embedding provider."
        )
    if require_llm and not settings.GROQ_API_KEY:
        raise RAGConfigurationError(
            "GROQ_API_KEY is required to generate assistant responses."
        )
    if settings.RAG_CHUNK_SIZE < 100:
        raise RAGConfigurationError("RAG_CHUNK_SIZE must be at least 100.")
    if not 0 <= settings.RAG_CHUNK_OVERLAP < settings.RAG_CHUNK_SIZE:
        raise RAGConfigurationError(
            "RAG_CHUNK_OVERLAP must be smaller than RAG_CHUNK_SIZE."
        )
    if settings.RAG_TOP_K < 1:
        raise RAGConfigurationError("RAG_TOP_K must be positive.")
    if settings.RAG_CHUNKS_PER_REQUEST < 1:
        raise RAGConfigurationError("RAG_CHUNKS_PER_REQUEST must be positive.")
    if settings.RAG_MAX_CHUNKS_PER_DOCUMENT < 1:
        raise RAGConfigurationError(
            "RAG_MAX_CHUNKS_PER_DOCUMENT must be positive."
        )
    if settings.IRIS_CHAT_MAX_CONTEXT_CHARS < 1000:
        raise RAGConfigurationError(
            "IRIS_CHAT_MAX_CONTEXT_CHARS must be at least 1000."
        )
    if settings.IRIS_CHAT_MAX_PROMPT_CHARS < 8000:
        raise RAGConfigurationError(
            "IRIS_CHAT_MAX_PROMPT_CHARS must be at least 8000."
        )
    if settings.IRIS_CHAT_REQUEST_TIMEOUT_SECONDS < 1:
        raise RAGConfigurationError(
            "IRIS_CHAT_REQUEST_TIMEOUT_SECONDS must be positive."
        )


def embedding_model_version():
    if settings.RAG_EMBEDDING_PROVIDER == "local":
        return LOCAL_EMBEDDING_MODEL
    return settings.RAG_EMBEDDING_MODEL
