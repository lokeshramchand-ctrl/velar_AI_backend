from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import AnomalyKind, Category, ExplainStatus, TransactionType


class DomainModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class Transaction(DomainModel):
    reference: str = Field(description="UPI transaction ID, unique per payment")
    date: datetime
    merchant: str
    amount: Decimal = Field(gt=0)
    txn_type: TransactionType
    category: Category = Category.OTHER
    raw_text: str

    def describe(self) -> str:
        """One sentence used both for embedding and as model context."""
        verb = "Paid" if self.txn_type is TransactionType.DEBIT else "Received"
        preposition = "to" if self.txn_type is TransactionType.DEBIT else "from"
        return (
            f"{verb} ₹{self.amount:,.2f} {preposition} {self.merchant} "
            f"on {self.date:%d %B %Y}, category {self.category}"
        )


class Statement(DomainModel):
    id: str = Field(description="SHA-256 of the uploaded PDF")
    period_start: date
    period_end: date
    total_debits: Decimal
    total_credits: Decimal
    transaction_count: int
    uploaded_at: datetime


class Anomaly(DomainModel):
    reference: str = Field(description="Reference of the flagged transaction")
    kind: AnomalyKind
    reason: str


class IngestionResult(DomainModel):
    statement: Statement
    transactions: list[Transaction]
    anomalies: list[Anomaly]


class Citation(DomainModel):
    reference: str
    score: float


class ExplainResponse(DomainModel):
    status: ExplainStatus
    answer: str
    citations: list[Citation] = []
