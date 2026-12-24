from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

from pymilvus import AsyncMilvusClient, DataType


@dataclass(frozen=True)
class SearchHit:
    reference: str
    score: float


class VectorStore(ABC):
    @abstractmethod
    async def ensure_collection(self) -> None: ...

    @abstractmethod
    async def upsert(
        self, owner_id: str, references: Sequence[str], vectors: Sequence[list[float]]
    ) -> None: ...

    @abstractmethod
    async def search(
        self, owner_id: str, vector: list[float], top_k: int, min_score: float
    ) -> list[SearchHit]:
        """Return the owner's closest transactions, best first, that score at least min_score."""


class MilvusVectorStore(VectorStore):
    """Holds only vectors and references. MongoDB stays the source of truth for the details."""

    def __init__(self, client: AsyncMilvusClient, collection: str, dimension: int) -> None:
        self._client = client
        self._collection = collection
        self._dimension = dimension

    async def ensure_collection(self) -> None:
        if await self._client.has_collection(self._collection):
            return
        schema = self._client.create_schema(auto_id=False)
        schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=256)
        schema.add_field("owner_id", DataType.VARCHAR, max_length=128)
        schema.add_field("reference", DataType.VARCHAR, max_length=64)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=self._dimension)

        index = self._client.prepare_index_params()
        index.add_index("vector", index_type="AUTOINDEX", metric_type="COSINE")
        # By default a search can miss rows written moments ago, so a question asked right after
        # an upload would find nothing.
        await self._client.create_collection(
            self._collection, schema=schema, index_params=index, consistency_level="Strong"
        )

    async def upsert(
        self, owner_id: str, references: Sequence[str], vectors: Sequence[list[float]]
    ) -> None:
        rows = [
            {
                "id": f"{owner_id}:{reference}",
                "owner_id": owner_id,
                "reference": reference,
                "vector": vector,
            }
            for reference, vector in zip(references, vectors, strict=True)
        ]
        if rows:
            await self._client.upsert(self._collection, rows)

    async def search(
        self, owner_id: str, vector: list[float], top_k: int, min_score: float
    ) -> list[SearchHit]:
        [matches] = await self._client.search(
            self._collection,
            data=[vector],
            filter="owner_id == {owner_id}",
            filter_params={"owner_id": owner_id},
            limit=top_k,
            output_fields=["reference"],
        )
        # With the COSINE metric, Milvus returns similarity as "distance": higher is closer.
        hits = [SearchHit(match["entity"]["reference"], match["distance"]) for match in matches]
        return [hit for hit in hits if hit.score >= min_score]
