from datetime import datetime
from decimal import Decimal

import pytest

from app.analysis.anomaly_detector import (
    CompositeAnomalyDetector,
    DuplicateTransactionRule,
    HighValueSpikeRule,
)
from app.analysis.categorizer import RuleBasedCategorizer
from app.core.enums import Category, TransactionType
from app.domain.models import Transaction
from app.parsing.gpay_pdf_parser import GPayPdfParser
from app.parsing.reconciler import Reconciler
from app.rag.explain_service import ExplainService
from app.rag.fallback import DeterministicExplainer
from app.rag.prompt_guard import PromptGuard
from app.services.ingestion_service import IngestionService
from tests.fakes import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    FakeStatementRepository,
    FakeTransactionRepository,
    FakeVectorStore,
)
from tests.fixtures.make_statement import SAMPLE_PDF


@pytest.fixture
def sample_pdf() -> bytes:
    return SAMPLE_PDF.read_bytes()


@pytest.fixture
def make_transaction():
    counter = iter(range(1, 1000))

    def make(
        merchant: str = "Swiggy",
        amount: str = "100",
        when: str = "2026-01-05T12:00:00+05:30",
        txn_type: TransactionType = TransactionType.DEBIT,
        category: Category = Category.FOOD,
    ) -> Transaction:
        return Transaction(
            reference=f"T{next(counter)}",
            date=datetime.fromisoformat(when),
            merchant=merchant,
            amount=Decimal(amount),
            txn_type=txn_type,
            category=category,
            raw_text=merchant,
        )

    return make


@pytest.fixture
def statements() -> FakeStatementRepository:
    return FakeStatementRepository()


@pytest.fixture
def transactions() -> FakeTransactionRepository:
    return FakeTransactionRepository()


@pytest.fixture
def vectors() -> FakeVectorStore:
    return FakeVectorStore()


@pytest.fixture
def llm() -> FakeLLMProvider:
    return FakeLLMProvider()


@pytest.fixture
def ingestion(statements, transactions, vectors) -> IngestionService:
    return IngestionService(
        parser=GPayPdfParser(),
        reconciler=Reconciler(),
        categorizer=RuleBasedCategorizer(),
        detector=CompositeAnomalyDetector([HighValueSpikeRule(), DuplicateTransactionRule()]),
        statements=statements,
        transactions=transactions,
        embeddings=FakeEmbeddingProvider(),
        vectors=vectors,
    )


@pytest.fixture
def explain_service(transactions, vectors, llm) -> ExplainService:
    return ExplainService(
        guard=PromptGuard(),
        embeddings=FakeEmbeddingProvider(),
        vectors=vectors,
        transactions=transactions,
        llm=llm,
        fallback=DeterministicExplainer(),
        top_k=10,
        min_score=0.2,
    )
