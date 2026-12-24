from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.domain.models import Anomaly, Statement, Transaction


class StatementRepository(ABC):
    @abstractmethod
    async def exists(self, owner_id: str, statement_id: str) -> bool: ...

    @abstractmethod
    async def save(self, owner_id: str, statement: Statement) -> None: ...


class TransactionRepository(ABC):
    """Saving is an upsert, so repeating a save is always safe."""

    @abstractmethod
    async def save_many(self, owner_id: str, transactions: Sequence[Transaction]) -> None: ...

    @abstractmethod
    async def get_many(self, owner_id: str, references: Sequence[str]) -> list[Transaction]: ...

    @abstractmethod
    async def save_anomalies(self, owner_id: str, anomalies: Sequence[Anomaly]) -> None: ...

    @abstractmethod
    async def get_anomalies(self, owner_id: str, references: Sequence[str]) -> list[Anomaly]: ...
