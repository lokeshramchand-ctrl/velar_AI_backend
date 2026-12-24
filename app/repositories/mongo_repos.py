from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from bson.codec_options import TypeCodec, TypeEncoder, TypeRegistry
from bson.decimal128 import Decimal128
from pymongo import AsyncMongoClient, ReplaceOne
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from app.domain.models import Anomaly, Statement, Transaction
from app.repositories.base import StatementRepository, TransactionRepository


class _DecimalCodec(TypeCodec):
    """Stores money as Decimal128, so amounts never pass through a float."""

    python_type = Decimal
    bson_type = Decimal128

    def transform_python(self, value: Decimal) -> Decimal128:
        return Decimal128(value)

    def transform_bson(self, value: Decimal128) -> Decimal:
        return value.to_decimal()


class _DateEncoder(TypeEncoder):
    """BSON has no date-only type, so a date is stored as midnight."""

    python_type = date

    def transform_python(self, value: date) -> datetime:
        return datetime.combine(value, time.min)


TYPE_REGISTRY = TypeRegistry([_DecimalCodec(), _DateEncoder()])


def create_mongo_client(uri: str) -> AsyncMongoClient:
    return AsyncMongoClient(
        uri, tz_aware=True, type_registry=TYPE_REGISTRY, serverSelectionTimeoutMS=5000
    )


class MongoStatementRepository(StatementRepository):
    def __init__(self, database: AsyncDatabase) -> None:
        self._statements = database["statements"]

    async def exists(self, owner_id: str, statement_id: str) -> bool:
        found = await self._statements.find_one({"_id": _key(owner_id, statement_id)}, {"_id": 1})
        return found is not None

    async def save(self, owner_id: str, statement: Statement) -> None:
        await _upsert(self._statements, owner_id, {statement.id: statement.model_dump()})


class MongoTransactionRepository(TransactionRepository):
    def __init__(self, database: AsyncDatabase) -> None:
        self._transactions = database["transactions"]
        self._anomalies = database["anomalies"]

    async def save_many(self, owner_id: str, transactions: Sequence[Transaction]) -> None:
        await _upsert(
            self._transactions, owner_id, {t.reference: t.model_dump() for t in transactions}
        )

    async def get_many(self, owner_id: str, references: Sequence[str]) -> list[Transaction]:
        keys = [_key(owner_id, reference) for reference in references]
        cursor = self._transactions.find({"_id": {"$in": keys}})
        return [Transaction.model_validate(document) async for document in cursor]

    async def save_anomalies(self, owner_id: str, anomalies: Sequence[Anomaly]) -> None:
        await _upsert(
            self._anomalies,
            owner_id,
            {f"{a.reference}:{a.kind}": a.model_dump() for a in anomalies},
        )

    async def get_anomalies(self, owner_id: str, references: Sequence[str]) -> list[Anomaly]:
        cursor = self._anomalies.find(
            {"owner_id": owner_id, "reference": {"$in": list(references)}}
        )
        return [Anomaly.model_validate(document) async for document in cursor]

    async def create_indexes(self) -> None:
        await self._anomalies.create_index(["owner_id", "reference"])


def _key(owner_id: str, natural_id: str) -> str:
    return f"{owner_id}:{natural_id}"


async def _upsert(
    collection: AsyncCollection, owner_id: str, documents: Mapping[str, dict[str, Any]]
) -> None:
    if not documents:
        return
    await collection.bulk_write(
        [
            ReplaceOne(
                {"_id": _key(owner_id, natural_id)}, {**document, "owner_id": owner_id}, upsert=True
            )
            for natural_id, document in documents.items()
        ],
        ordered=False,
    )
