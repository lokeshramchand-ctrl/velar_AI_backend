import io
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pdfplumber

from app.core.enums import TransactionType
from app.core.exceptions import StatementParseError
from app.domain.models import Transaction
from app.parsing.base import ParsedStatement, StatementParser

# Google Pay India prints local times without an offset.
_IST = timezone(timedelta(hours=5, minutes=30))
_MAX_PAGES = 200

# 01 January 2026 - 31 January 2026 ₹12,345.50 ₹65,000
_HEADER = re.compile(
    r"(?P<start>\d{2} \w+ \d{4}) - (?P<end>\d{2} \w+ \d{4}) "
    r"₹(?P<debits>\d[\d,]*(?:\.\d+)?) ₹(?P<credits>\d[\d,]*(?:\.\d+)?)"
)

# 03 Jan, 2026 Paid to Swiggy ₹450
# 08:15 PM UPI Transaction ID: 110000000001
# Paid by HDFC Bank 1234
_RECORD = re.compile(
    r"^(?P<date>\d{2} \w{3}, \d{4}) (?P<direction>Paid to|Received from) "
    r"(?P<merchant>.+?) ₹(?P<amount>\d[\d,]*(?:\.\d+)?)\n"
    r"(?P<time>\d{1,2}:\d{2} [AP]M) UPI Transaction ID: (?P<reference>\d+)$",
    re.MULTILINE,
)


class GPayPdfParser(StatementParser):
    def parse(self, pdf: bytes) -> ParsedStatement:
        return self.parse_text(self._extract_text(pdf))

    def parse_text(self, text: str) -> ParsedStatement:
        header = _HEADER.search(text)
        if header is None:
            raise StatementParseError("This does not look like a Google Pay statement")
        try:
            return ParsedStatement(
                period_start=self._to_date(header["start"]),
                period_end=self._to_date(header["end"]),
                declared_debits=self._to_amount(header["debits"]),
                declared_credits=self._to_amount(header["credits"]),
                transactions=[self._to_transaction(record) for record in _RECORD.finditer(text)],
            )
        except ValueError as error:  # an impossible date or a zero amount
            raise StatementParseError("The statement contains an unreadable value") from error

    @staticmethod
    def _extract_text(pdf: bytes) -> str:
        try:
            with pdfplumber.open(io.BytesIO(pdf)) as document:
                if len(document.pages) > _MAX_PAGES:
                    raise StatementParseError(
                        f"Statements over {_MAX_PAGES} pages are not supported"
                    )
                # Google Pay sets words close together. The default x_tolerance of 3 can join them,
                # turning "Paid to Swiggy" into "PaidtoSwiggy".
                return "\n".join(page.extract_text(x_tolerance=1) for page in document.pages)
        except StatementParseError:
            raise
        except Exception as error:  # pdfplumber surfaces many low-level errors for a bad file
            raise StatementParseError("The PDF is damaged or password-protected") from error

    def _to_transaction(self, record: re.Match[str]) -> Transaction:
        paid = record["direction"] == "Paid to"
        return Transaction(
            reference=record["reference"],
            date=self._to_datetime(f"{record['date']} {record['time']}"),
            merchant=record["merchant"],
            amount=self._to_amount(record["amount"]),
            txn_type=TransactionType.DEBIT if paid else TransactionType.CREDIT,
            raw_text=record[0],
        )

    @staticmethod
    def _to_amount(printed: str) -> Decimal:
        return Decimal(printed.replace(",", ""))

    @staticmethod
    def _to_date(printed: str) -> date:
        return datetime.strptime(printed, "%d %B %Y").date()

    @staticmethod
    def _to_datetime(printed: str) -> datetime:
        return datetime.strptime(printed, "%d %b, %Y %I:%M %p").replace(tzinfo=_IST)
