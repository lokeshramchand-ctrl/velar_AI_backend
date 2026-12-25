"""In-memory stand-ins for every external system."""

import math
import re
from collections.abc import Sequence
from zlib import crc32

from app.core.exceptions import LLMError
from app.domain.models import Anomaly, Statement, Transaction
from app.rag.embeddings import EmbeddingProvider
from app.rag.llm_provider import LLMProvider
from app.rag.vector_store import SearchHit, VectorStore
from app.repositories.base import StatementRepository, TransactionRepository


class FakeStatementRepository(StatementRepository):
    def __init__(self) -> None:
        self.saved: dict[tuple[str, str], Statement] = {}

    async def exists(self, owner_id: str, statement_id: str) -> bool:
        return (owner_id, statement_id) in self.saved

    async def save(self, owner_id: str, statement: Statement) -> None:
        self.saved[owner_id, statement.id] = statement


class FakeTransactionRepository(TransactionRepository):
    def __init__(self) -> None:
        self.transactions: dict[tuple[str, str], Transaction] = {}
        self.anomalies: dict[tuple[str, str, str], Anomaly] = {}

    async def save_many(self, owner_id: str, transactions: Sequence[Transaction]) -> None:
        self.transactions |= {(owner_id, t.reference): t for t in transactions}

    async def get_many(self, owner_id: str, references: Sequence[str]) -> list[Transaction]:
        keys = [(owner_id, reference) for reference in references]
        return [self.transactions[key] for key in keys if key in self.transactions]

    async def save_anomalies(self, owner_id: str, anomalies: Sequence[Anomaly]) -> None:
        self.anomalies |= {(owner_id, a.reference, a.kind): a for a in anomalies}

    async def get_anomalies(self, owner_id: str, references: Sequence[str]) -> list[Anomaly]:
        return [
            anomaly
            for (owner, reference, _), anomaly in self.anomalies.items()
            if owner == owner_id and reference in references
        ]


class FakeEmbeddingProvider(EmbeddingProvider):
    """Texts that share words get similar vectors."""

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [await self.embed_query(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * 512
        for word in re.findall(r"[a-z]+", text.lower()):
            vector[crc32(word.encode()) % len(vector)] += 1.0
        return vector


class FakeVectorStore(VectorStore):
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], list[float]] = {}
        self.fail_next_upsert = False

    async def ensure_collection(self) -> None:
        pass

    async def upsert(
        self, owner_id: str, references: Sequence[str], vectors: Sequence[list[float]]
    ) -> None:
        if self.fail_next_upsert:
            self.fail_next_upsert = False
            raise ConnectionError("vector store is down")
        pairs = zip(references, vectors, strict=True)
        self.rows |= {(owner_id, reference): vector for reference, vector in pairs}

    async def search(
        self, owner_id: str, vector: list[float], top_k: int, min_score: float
    ) -> list[SearchHit]:
        hits = [
            SearchHit(reference, _cosine(vector, stored))
            for (owner, reference), stored in self.rows.items()
            if owner == owner_id
        ]
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return [hit for hit in hits[:top_k] if hit.score >= min_score]


class FakeLLMProvider(LLMProvider):
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.is_down = False
        self.answer = "You spent money on food."

    async def generate(self, system: str, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.is_down:
            raise LLMError("The language model is unavailable")
        return self.answer


def _cosine(a: list[float], b: list[float]) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return math.sumprod(a, b) / norm if norm else 0.0
