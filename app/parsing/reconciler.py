from decimal import Decimal

from app.core.enums import TransactionType
from app.core.exceptions import ReconciliationError
from app.parsing.base import ParsedStatement


class Reconciler:
    """Proves no payment was missed: parsed amounts must equal the printed totals."""

    def reconcile(self, statement: ParsedStatement) -> None:
        self._check(statement, TransactionType.DEBIT, statement.declared_debits)
        self._check(statement, TransactionType.CREDIT, statement.declared_credits)

    @staticmethod
    def _check(statement: ParsedStatement, txn_type: TransactionType, declared: Decimal) -> None:
        parsed = sum(
            (t.amount for t in statement.transactions if t.txn_type is txn_type), Decimal(0)
        )
        if parsed != declared:
            raise ReconciliationError(
                f"{txn_type} total mismatch: the statement says ₹{declared:,.2f}, "
                f"but the parsed transactions add up to ₹{parsed:,.2f}"
            )
