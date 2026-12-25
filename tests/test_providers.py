"""The Ollama, Milvus and MongoDB adapters, checked without a running server."""

import asyncio
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, create_autospec

import bson
import httpx
import pytest
from bson.codec_options import CodecOptions
from pymilvus import AsyncMilvusClient

from app.core.exceptions import EmbeddingError, LLMError
from app.domain.models import Transaction
from app.rag.embeddings import OllamaEmbeddingProvider
from app.rag.llm_provider import OllamaLLMProvider
from app.rag.vector_store import MilvusVectorStore, SearchHit
from app.repositories.mongo_repos import TYPE_REGISTRY


def ollama(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://ollama")


async def test_llm_returns_the_trimmed_answer():
    client = ollama(lambda _: httpx.Response(200, json={"response": " Hello \n"}))
    assert await OllamaLLMProvider(client, "model", 1).generate("system", "prompt") == "Hello"


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(500),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"response": " "}),
        httpx.Response(200, json={"response": "You spent", "done_reason": "length"}),
    ],
)
async def test_llm_turns_a_bad_reply_into_llm_error(reply):
    with pytest.raises(LLMError):
        await OllamaLLMProvider(ollama(lambda _: reply), "model", 1).generate("system", "prompt")


async def test_llm_gives_up_at_the_deadline():
    async def hang(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(30)

    with pytest.raises(LLMError):
        await OllamaLLMProvider(ollama(hang), "model", 0.01).generate("system", "prompt")


async def test_embeddings_reject_vectors_of_the_wrong_size():
    client = ollama(lambda _: httpx.Response(200, json={"embeddings": [[0.1, 0.2]]}))
    assert await OllamaEmbeddingProvider(client, "model", 2, 1).embed_query("food") == [0.1, 0.2]
    with pytest.raises(EmbeddingError):
        await OllamaEmbeddingProvider(client, "model", 3, 1).embed_query("food")


async def test_vector_search_is_limited_to_the_owner_and_minimum_score():
    client = create_autospec(AsyncMilvusClient, instance=True)
    client.search = AsyncMock(
        return_value=[
            [
                {"distance": 0.9, "entity": {"reference": "near"}},
                {"distance": 0.3, "entity": {"reference": "far"}},
            ]
        ]
    )
    hits = await MilvusVectorStore(client, "transactions", 2).search("alice", [1.0, 0.0], 5, 0.5)

    assert hits == [SearchHit("near", 0.9)]
    assert client.search.call_args.kwargs["filter_params"] == {"owner_id": "alice"}


def test_money_and_dates_survive_the_mongodb_encoding(make_transaction):
    options = CodecOptions(type_registry=TYPE_REGISTRY, tz_aware=True)
    transaction = make_transaction(amount="80634.04")
    encoded = bson.encode(
        {**transaction.model_dump(), "day": date(2026, 1, 5)}, codec_options=options
    )
    decoded = bson.decode(encoded, codec_options=options)

    assert Transaction.model_validate(decoded) == transaction
    assert decoded["amount"] == Decimal("80634.04")


def test_a_late_night_payment_keeps_its_local_date_after_storage(make_transaction):
    options = CodecOptions(type_registry=TYPE_REGISTRY, tz_aware=True)
    transaction = make_transaction(when="2026-01-03T01:30:00+05:30")  # still 2 January in UTC
    stored = bson.encode(transaction.model_dump(), codec_options=options)
    loaded = Transaction.model_validate(bson.decode(stored, codec_options=options))

    assert "03 January 2026" in transaction.describe()
    assert loaded.describe() == transaction.describe()
