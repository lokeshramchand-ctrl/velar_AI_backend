from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.models import Transaction


@dataclass(frozen=True)
class ParsedStatement:
    period_start: date
    period_end: date
    declared_debits: Decimal
    declared_credits: Decimal
    transactions: list[Transaction]


class StatementParser(ABC):
    @abstractmethod
    def parse(self, pdf: bytes) -> ParsedStatement:
        """Raise StatementParseError if the file is not a statement this parser understands."""
