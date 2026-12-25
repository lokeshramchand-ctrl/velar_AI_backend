from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from app.core.enums import Category, TransactionType
from app.domain.models import Anomaly, Transaction


class DeterministicExplainer:
    """Answers with plain arithmetic when the language model cannot."""

    def explain(self, transactions: Sequence[Transaction], anomalies: Sequence[Anomaly]) -> str:
        spent: dict[Category, Decimal] = defaultdict(Decimal)
        received = Decimal(0)
        for transaction in transactions:
            if transaction.txn_type is TransactionType.DEBIT:
                spent[transaction.category] += transaction.amount
            else:
                received += transaction.amount

        lines = [
            f"Matching transactions: {len(transactions)}",
            f"Spent in total, all categories: ₹{sum(spent.values(), Decimal(0)):,.2f}",
            f"Received in total: ₹{received:,.2f}",
        ]
        lines += [
            f"Spent on {category}: ₹{amount:,.2f}"
            for category, amount in sorted(spent.items(), key=lambda item: item[1], reverse=True)
        ]
        lines += [f"Flagged: {a.reason}" for a in anomalies]
        return "\n".join(lines)
