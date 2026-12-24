import re
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence

from app.core.enums import Category, TransactionType
from app.domain.models import Transaction

DEFAULT_KEYWORDS: Mapping[Category, Sequence[str]] = {
    Category.FOOD: (
        "swiggy", "zomato", "blinkit", "zepto", "restaurant", "cafe", "bakery", "canteen",
        "pizza", "dominos", "starbucks", "tiffins", "supermarket", "bigbasket",
    ),
    Category.TRANSPORT: (
        "uber", "ola", "rapido", "metro", "irctc", "redbus", "petrol", "fuel", "indigo", "fastag",
    ),
    Category.SHOPPING: (
        "amazon", "flipkart", "myntra", "ajio", "meesho", "decathlon", "ikea", "zudio", "croma",
    ),
    Category.BILLS: (
        "airtel", "jio", "electricity", "broadband", "recharge", "insurance", "rent", "gas",
        "netflix", "spotify", "hotstar", "youtube premium",
    ),
}  # fmt: skip


class CategorizerStrategy(ABC):
    @abstractmethod
    def categorize(self, transaction: Transaction) -> Category: ...


class RuleBasedCategorizer(CategorizerStrategy):
    """First matching keyword wins. Money received from an unknown sender counts as a transfer."""

    def __init__(self, keywords: Mapping[Category, Sequence[str]] = DEFAULT_KEYWORDS) -> None:
        # Whole words only, so "Coca Cola" is not mistaken for the cab company "Ola".
        self._patterns = {
            category: re.compile(rf"\b(?:{'|'.join(map(re.escape, words))})\b", re.IGNORECASE)
            for category, words in keywords.items()
        }

    def categorize(self, transaction: Transaction) -> Category:
        for category, pattern in self._patterns.items():
            if pattern.search(transaction.merchant):
                return category
        if transaction.txn_type is TransactionType.CREDIT:
            return Category.TRANSFER
        return Category.OTHER
