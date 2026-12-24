from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.core.enums import TransactionType
from app.core.exceptions import ReconciliationError, StatementParseError
from app.parsing.gpay_pdf_parser import GPayPdfParser
from app.parsing.reconciler import Reconciler
from tests.fixtures.make_statement import SAMPLE_PAYMENTS, Payment, statement_lines

parser = GPayPdfParser()


def parse(lines: list[str]):
    return parser.parse_text("\n".join(lines))


def test_reads_every_payment_from_the_sample_pdf(sample_pdf):
    statement = parser.parse(sample_pdf)

    assert [t.merchant for t in statement.transactions] == [p.merchant for p in SAMPLE_PAYMENTS]
    assert statement.period_start.isoformat() == "2026-01-01"
    assert statement.declared_debits == Decimal("12731.50")
    assert statement.declared_credits == Decimal("65500")
    Reconciler().reconcile(statement)


def test_reads_each_field_of_a_payment(sample_pdf):
    swiggy = parser.parse(sample_pdf).transactions[1]

    assert swiggy.reference == "110000000002"
    assert swiggy.amount == Decimal("450")
    assert swiggy.txn_type is TransactionType.DEBIT
    assert swiggy.date == datetime(2026, 1, 2, 3, 45, tzinfo=UTC)  # 09:15 in India
    assert swiggy.raw_text.startswith("02 Jan, 2026 Paid to Swiggy ₹450")


@pytest.mark.parametrize("pdf", [b"", b"not a pdf", b"%PDF-1.7 truncated"])
def test_rejects_a_damaged_file(pdf):
    with pytest.raises(StatementParseError, match="damaged"):
        parser.parse(pdf)


def test_rejects_another_kind_of_document():
    with pytest.raises(StatementParseError, match="Google Pay"):
        parse(["Electricity bill", "Total ₹500"])


def test_rejects_an_impossible_date():
    lines = [line.replace("02 Jan, 2026", "32 Jan, 2026") for line in statement_lines()]
    with pytest.raises(StatementParseError, match="unreadable"):
        parse(lines)


def test_reconciliation_fails_when_a_payment_is_unreadable():
    lines = [line.replace("Paid to Zomato", "Pald to Zomato") for line in statement_lines()]
    with pytest.raises(ReconciliationError, match="12,731.50.*12,411.50"):
        Reconciler().reconcile(parse(lines))


def test_reconciliation_catches_a_one_paisa_difference():
    statement = parse(statement_lines(declared_debits="12,731.51"))
    with pytest.raises(ReconciliationError, match="DEBIT"):
        Reconciler().reconcile(statement)


def test_reconciliation_is_exact_where_floats_are_not():
    payments = [Payment("2026-01-02 09:15", "Paid to", "Swiggy", "0.10")] * 3
    assert 0.1 + 0.1 + 0.1 != 0.3
    Reconciler().reconcile(parse(statement_lines(payments)))
