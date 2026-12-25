from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import timedelta
from decimal import Decimal
from statistics import median

from app.core.enums import AnomalyKind, TransactionType
from app.domain.models import Anomaly, Transaction


class AnomalyDetectorStrategy(ABC):
    @abstractmethod
    def detect(self, transactions: Sequence[Transaction]) -> list[Anomaly]: ...


class HighValueSpikeRule(AnomalyDetectorStrategy):
    """Flags a payment far above the median for its category.

    The median is used because one huge payment would drag an average up and hide itself.
    """

    def __init__(self, multiplier: int = 5, min_samples: int = 5) -> None:
        self._multiplier = multiplier
        self._min_samples = min_samples

    def detect(self, transactions: Sequence[Transaction]) -> list[Anomaly]:
        by_category = defaultdict(list)
        for transaction in _debits(transactions):
            by_category[transaction.category].append(transaction)

        anomalies = []
        for category, group in by_category.items():
            if len(group) < self._min_samples:
                continue
            typical = median(t.amount for t in group)
            anomalies += [
                Anomaly(
                    reference=t.reference,
                    kind=AnomalyKind.HIGH_VALUE,
                    reason=f"₹{t.amount:,.2f} to {t.merchant} is over {self._multiplier}x "
                    f"the usual ₹{typical:,.2f} for {category}",
                )
                for t in group
                if t.amount > typical * self._multiplier
            ]
        return anomalies


class DuplicateTransactionRule(AnomalyDetectorStrategy):
    """Flags a repeat payment of the same amount to the same merchant within a short window."""

    def __init__(self, window: timedelta = timedelta(minutes=10)) -> None:
        self._window = window

    def detect(self, transactions: Sequence[Transaction]) -> list[Anomaly]:
        last_seen: dict[tuple[str, Decimal], Transaction] = {}
        anomalies = []
        for transaction in sorted(_debits(transactions), key=lambda t: t.date):
            key = (transaction.merchant.casefold(), transaction.amount)
            previous = last_seen.get(key)
            if previous and transaction.date - previous.date <= self._window:
                minutes = (transaction.date - previous.date) // timedelta(minutes=1)
                anomalies.append(
                    Anomaly(
                        reference=transaction.reference,
                        kind=AnomalyKind.DUPLICATE,
                        reason=f"₹{transaction.amount:,.2f} was paid to {transaction.merchant} "
                        f"twice, {minutes} minutes apart",
                    )
                )
            last_seen[key] = transaction
        return anomalies


class CompositeAnomalyDetector(AnomalyDetectorStrategy):
    """Runs several rules as if they were one."""

    def __init__(self, rules: Sequence[AnomalyDetectorStrategy]) -> None:
        self._rules = rules

    def detect(self, transactions: Sequence[Transaction]) -> list[Anomaly]:
        return [anomaly for rule in self._rules for anomaly in rule.detect(transactions)]


def _debits(transactions: Iterable[Transaction]) -> Iterable[Transaction]:
    return (t for t in transactions if t.txn_type is TransactionType.DEBIT)
