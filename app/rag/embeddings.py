import asyncio
from abc import ABC, abstractmethod
from collections.abc import Sequence
from itertools import batched

import httpx

from app.core.exceptions import EmbeddingError

_BATCH_SIZE = 64


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]: ...


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Uses the task prefixes that nomic-embed-text was trained with."""

    def __init__(
        self, client: httpx.AsyncClient, model: str, dimension: int, timeout_seconds: float
    ) -> None:
        self._client = client
        self._model = model
        self._dimension = dimension
        self._timeout_seconds = timeout_seconds

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for batch in batched(texts, _BATCH_SIZE):
            vectors += await self._embed([f"search_document: {text}" for text in batch])
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        return (await self._embed([f"search_query: {text}"]))[0]

    async def _embed(self, inputs: list[str]) -> list[list[float]]:
        try:
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.post(
                    "/api/embed", json={"model": self._model, "input": inputs}, timeout=None
                )
            response.raise_for_status()
            vectors = response.json()["embeddings"]
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError) as error:
            raise EmbeddingError("The embedding model is unavailable") from error
        if len(vectors) != len(inputs) or any(len(v) != self._dimension for v in vectors):
            raise EmbeddingError(f"Expected {len(inputs)} vectors of size {self._dimension}")
        return vectors
