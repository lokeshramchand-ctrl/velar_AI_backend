import pytest

from app.analysis.anomaly_detector import (
    CompositeAnomalyDetector,
    DuplicateTransactionRule,
    HighValueSpikeRule,
)
from app.analysis.categorizer import RuleBasedCategorizer
from app.core.enums import AnomalyKind, Category, TransactionType


@pytest.mark.parametrize(
    ("merchant", "expected"),
    [
        ("SWIGGY LIMITED", Category.FOOD),
        ("Uber India", Category.TRANSPORT),
        ("Amazon", Category.SHOPPING),
        ("Airtel Broadband", Category.BILLS),
        ("Asha Rao", Category.OTHER),
        ("Coca Cola", Category.OTHER),  # contains "ola", but is not a cab ride
    ],
)
def test_categorizes_by_whole_keyword(make_transaction, merchant, expected):
    assert RuleBasedCategorizer().categorize(make_transaction(merchant)) is expected


def test_money_from_an_unknown_sender_is_a_transfer(make_transaction):
    credit = make_transaction("Ravi Kumar", txn_type=TransactionType.CREDIT)
    assert RuleBasedCategorizer().categorize(credit) is Category.TRANSFER


def test_flags_a_payment_far_above_the_category_median(make_transaction):
    usual = [make_transaction(amount=amount) for amount in ("90", "100", "110", "120")]
    spike = make_transaction(amount="5000")
    [anomaly] = HighValueSpikeRule().detect([*usual, spike])
    assert (anomaly.reference, anomaly.kind) == (spike.reference, AnomalyKind.HIGH_VALUE)


def test_needs_enough_payments_before_calling_one_a_spike(make_transaction):
    few = [make_transaction(amount=amount) for amount in ("90", "100", "5000")]
    assert HighValueSpikeRule().detect(few) == []


def test_flags_the_second_of_two_identical_payments(make_transaction):
    second = make_transaction(when="2026-01-05T12:03:00+05:30")
    first = make_transaction(when="2026-01-05T12:00:00+05:30")
    [anomaly] = DuplicateTransactionRule().detect([second, first])
    assert (anomaly.reference, anomaly.kind) == (second.reference, AnomalyKind.DUPLICATE)


@pytest.mark.parametrize(
    "other",
    [
        {"when": "2026-01-05T13:00:00+05:30"},
        {"amount": "101"},
        {"merchant": "Zomato"},
        {"txn_type": TransactionType.CREDIT},
    ],
)
def test_does_not_flag_payments_that_differ(make_transaction, other):
    assert DuplicateTransactionRule().detect([make_transaction(), make_transaction(**other)]) == []


def test_composite_combines_every_rule(make_transaction):
    payments = [make_transaction(amount=a) for a in ("90", "100", "110", "120", "5000", "5000")]
    found = CompositeAnomalyDetector([HighValueSpikeRule(), DuplicateTransactionRule()]).detect(
        payments
    )
    assert {a.kind for a in found} == {AnomalyKind.HIGH_VALUE, AnomalyKind.DUPLICATE}
