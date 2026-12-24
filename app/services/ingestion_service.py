import asyncio
import hashlib
from datetime import UTC, datetime

from app.analysis.anomaly_detector import AnomalyDetectorStrategy
from app.analysis.categorizer import CategorizerStrategy
from app.core.exceptions import DuplicateStatementError
from app.domain.models import IngestionResult, Statement
from app.parsing.base import StatementParser
from app.parsing.reconciler import Reconciler
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.repositories.base import StatementRepository, TransactionRepository


class IngestionService:
    def __init__(
        self,
        parser: StatementParser,
        reconciler: Reconciler,
        categorizer: CategorizerStrategy,
        detector: AnomalyDetectorStrategy,
        statements: StatementRepository,
        transactions: TransactionRepository,
        embeddings: EmbeddingProvider,
        vectors: VectorStore,
    ) -> None:
        self._parser = parser
        self._reconciler = reconciler
        self._categorizer = categorizer
        self._detector = detector
        self._statements = statements
        self._transactions = transactions
        self._embeddings = embeddings
        self._vectors = vectors

    async def ingest(self, owner_id: str, pdf: bytes) -> IngestionResult:
        statement_id = hashlib.sha256(pdf).hexdigest()
        if await self._statements.exists(owner_id, statement_id):
            raise DuplicateStatementError("This statement has already been uploaded")

        # Parsing is CPU-bound: in a thread, it cannot stall every other request.
        parsed = await asyncio.to_thread(self._parser.parse, pdf)
        self._reconciler.reconcile(parsed)

        transactions = [
            t.model_copy(update={"category": self._categorizer.categorize(t)})
            for t in parsed.transactions
        ]
        anomalies = self._detector.detect(transactions)
        embeddings = await self._embeddings.embed_documents([t.describe() for t in transactions])
        statement = Statement(
            id=statement_id,
            period_start=parsed.period_start,
            period_end=parsed.period_end,
            total_debits=parsed.declared_debits,
            total_credits=parsed.declared_credits,
            transaction_count=len(transactions),
            uploaded_at=datetime.now(UTC),
        )

        # The statement is saved last and marks the upload as complete. If any earlier step
        # fails, the same file can be uploaded again and the upserts repair the partial data.
        await self._transactions.save_many(owner_id, transactions)
        await self._transactions.save_anomalies(owner_id, anomalies)
        await self._vectors.upsert(owner_id, [t.reference for t in transactions], embeddings)
        await self._statements.save(owner_id, statement)
        return IngestionResult(statement=statement, transactions=transactions, anomalies=anomalies)
