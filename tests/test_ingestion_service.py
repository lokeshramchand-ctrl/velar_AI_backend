from decimal import Decimal

import pytest

from app.core.enums import AnomalyKind, Category
from app.core.exceptions import DuplicateStatementError


async def test_stores_transactions_vectors_and_statement(
    ingestion, sample_pdf, transactions, vectors, statements
):
    result = await ingestion.ingest("alice", sample_pdf)

    assert result.statement.transaction_count == 15
    assert result.statement.total_debits == Decimal("12731.50")
    assert transactions.transactions.keys() == vectors.rows.keys()
    assert ("alice", result.statement.id) in statements.saved


async def test_categorizes_and_flags_transactions(ingestion, sample_pdf):
    result = await ingestion.ingest("alice", sample_pdf)

    merchants = {t.reference: t.merchant for t in result.transactions}
    flagged = {(merchants[a.reference], a.kind) for a in result.anomalies}
    assert flagged == {
        ("Grand Restaurant", AnomalyKind.HIGH_VALUE),
        ("Flipkart", AnomalyKind.DUPLICATE),
    }
    assert result.transactions[1].category is Category.FOOD


async def test_rejects_the_same_file_twice_per_owner(ingestion, sample_pdf):
    await ingestion.ingest("alice", sample_pdf)
    with pytest.raises(DuplicateStatementError):
        await ingestion.ingest("alice", sample_pdf)
    await ingestion.ingest("bob", sample_pdf)


async def test_a_failed_upload_can_be_retried(ingestion, sample_pdf, transactions, vectors):
    vectors.fail_next_upsert = True
    with pytest.raises(ConnectionError):
        await ingestion.ingest("alice", sample_pdf)

    await ingestion.ingest("alice", sample_pdf)
    assert len(transactions.transactions) == len(vectors.rows) == 15
