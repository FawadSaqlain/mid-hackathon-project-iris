import hashlib
import json
import math
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

from .config import (
    EMBEDDING_DIMENSIONS,
    validate_rag_configuration,
)
from .exceptions import RAGProviderError


EMBEDDING_ENDPOINT = "https://router.huggingface.co/v1/embeddings"
MAX_EMBEDDING_BATCH_SIZE = 8


def _local_vector(text):
    tokens = re.findall(r"[a-z0-9]+", text.casefold())
    features = [f"word:{token}" for token in tokens]
    features.extend(
        f"pair:{left}:{right}"
        for left, right in zip(tokens, tokens[1:])
    )
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for feature in features or ["empty"]:
        digest = hashlib.blake2b(
            feature.encode("utf-8"),
            digest_size=8,
        ).digest()
        index = int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSIONS
        vector[index] += 1.0 if digest[4] & 1 else -1.0
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude:
        vector = [value / magnitude for value in vector]
    return vector


def embed_texts(texts):
    validate_rag_configuration()
    if not texts:
        return []
    if settings.RAG_EMBEDDING_PROVIDER == "local":
        return [_local_vector(text) for text in texts]
    vectors = []
    for offset in range(0, len(texts), MAX_EMBEDDING_BATCH_SIZE):
        batch = texts[offset : offset + MAX_EMBEDDING_BATCH_SIZE]
        payload = json.dumps(
            {
                "model": settings.RAG_EMBEDDING_MODEL,
                "input": batch,
            }
        ).encode("utf-8")
        request = Request(
            EMBEDDING_ENDPOINT,
            data=payload,
            headers={
                "Authorization": f"Bearer {settings.HF_TOKEN}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(
                request,
                timeout=settings.IRIS_CHAT_REQUEST_TIMEOUT_SECONDS,
            ) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise RAGProviderError(
                f"Embedding provider rejected the request (HTTP {exc.code}). "
                "Check HF_TOKEN and model availability."
            ) from None
        except (TimeoutError, URLError, OSError) as exc:
            raise RAGProviderError(
                "Embedding provider is temporarily unavailable."
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RAGProviderError(
                "Embedding provider returned an invalid response."
            ) from exc

        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, list) or len(data) != len(batch):
            raise RAGProviderError(
                "Embedding provider returned an unexpected number of vectors."
            )
        try:
            ordered = sorted(data, key=lambda item: item["index"])
            batch_vectors = [
                [float(value) for value in item["embedding"]]
                for item in ordered
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise RAGProviderError(
                "Embedding provider returned malformed vectors."
            ) from exc
        if any(len(vector) != EMBEDDING_DIMENSIONS for vector in batch_vectors):
            raise RAGProviderError(
                "Embedding provider returned a vector with the wrong dimension."
            )
        vectors.extend(batch_vectors)
    return vectors
