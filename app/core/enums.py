from enum import StrEnum


class TransactionType(StrEnum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class Category(StrEnum):
    FOOD = "Food"
    TRANSPORT = "Transport"
    SHOPPING = "Shopping"
    BILLS = "Bills"
    TRANSFER = "Transfer"
    OTHER = "Other"


class AnomalyKind(StrEnum):
    HIGH_VALUE = "HIGH_VALUE"
    DUPLICATE = "DUPLICATE"


class ExplainStatus(StrEnum):
    ANSWERED = "ANSWERED"
    FALLBACK = "FALLBACK"
    INSUFFICIENT_CONTEXT = "INSUFFICIENT_CONTEXT"
