class RAGError(Exception):
    """Base error for safe chatbot and indexing failures."""


class RAGConfigurationError(RAGError):
    pass


class RAGProviderError(RAGError):
    pass


class RAGIndexingError(RAGError):
    pass
