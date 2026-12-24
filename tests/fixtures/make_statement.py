"""Builds a synthetic Google Pay statement. Every name and number here is invented.

Regenerate the sample PDF with any font that contains the rupee sign:
    python -m tests.fixtures.make_statement path/to/DejaVuSans.ttf
"""

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

SAMPLE_PDF = Path(__file__).with_name("gpay_statement.pdf")
_DISCLAIMER = "Note: This statement reflects payments made by you on the Google Pay app."


@dataclass(frozen=True)
class Payment:
    when: str
    direction: str
    merchant: str
    amount: str


SAMPLE_PAYMENTS = (
    Payment("2026-01-01 10:00", "Received from", "Acme Technologies", "65000"),
    Payment("2026-01-02 09:15", "Paid to", "Swiggy", "450"),
    Payment("2026-01-03 20:40", "Paid to", "Zomato", "320"),
    Payment("2026-01-04 08:30", "Paid to", "Uber India", "240"),
    Payment("2026-01-05 11:05", "Paid to", "Airtel Broadband", "799"),
    Payment("2026-01-05 21:10", "Paid to", "Swiggy", "510.50"),
    Payment("2026-01-07 16:45", "Paid to", "Amazon", "1299"),
    Payment("2026-01-08 19:20", "Paid to", "Blinkit", "275"),
    Payment("2026-01-10 18:02", "Paid to", "Flipkart", "899"),
    Payment("2026-01-10 18:05", "Paid to", "Flipkart", "899"),
    Payment("2026-01-12 17:30", "Paid to", "Corner Bakery", "180"),
    Payment("2026-01-15 09:00", "Paid to", "City Metro Rail", "60"),
    Payment("2026-01-18 12:00", "Paid to", "Asha Rao", "2000"),
    Payment("2026-01-20 21:30", "Paid to", "Grand Restaurant", "4800"),
    Payment("2026-01-25 14:00", "Received from", "Ravi Kumar", "500"),
)


def statement_lines(
    payments: Sequence[Payment] = SAMPLE_PAYMENTS, declared_debits: str | None = None
) -> list[str]:
    debits = declared_debits or _total(payments, "Paid to")
    credits = _total(payments, "Received from")
    lines = [
        "Transaction statement",
        f"01 January 2026 - 31 January 2026 ₹{debits} ₹{credits}",
        "Date & time Transaction details Amount",
    ]
    for number, payment in enumerate(payments, start=1):
        when = datetime.fromisoformat(payment.when)
        bank = "Paid by" if payment.direction == "Paid to" else "Paid to"
        lines += [
            f"{when:%d %b, %Y} {payment.direction} {payment.merchant} ₹{_printed(payment.amount)}",
            f"{when:%I:%M %p} UPI Transaction ID: {110000000000 + number}",
            f"{bank} Example Bank 1234",
        ]
    return [*lines, _DISCLAIMER]


def _total(payments: Sequence[Payment], direction: str) -> str:
    amounts = (Decimal(p.amount) for p in payments if p.direction == direction)
    return _printed(str(sum(amounts, Decimal(0))))


def _printed(amount: str) -> str:
    return f"{Decimal(amount):,.2f}".removesuffix(".00")


def write_pdf(path: Path, font: Path) -> None:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_creation_date(datetime(2026, 1, 31))
    pdf.add_font("statement", fname=font)
    pdf.set_font("statement", size=10)
    pdf.add_page()
    for line in statement_lines():
        pdf.cell(text=line, new_x="LMARGIN", new_y="NEXT", h=7)
    pdf.output(str(path))


if __name__ == "__main__":
    write_pdf(SAMPLE_PDF, Path(sys.argv[1]))
