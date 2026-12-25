from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import AnomalyKind, Category, ExplainStatus, TransactionType

# Google Pay India prints local times without an offset.
IST = timezone(timedelta(hours=5, minutes=30))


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
            # MongoDB returns UTC, which is still the previous day until 5:30 AM in India.
            f"on {self.date.astimezone(IST):%d %B %Y}, category {self.category}"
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
