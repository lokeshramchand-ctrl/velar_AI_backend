import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pymilvus import AsyncMilvusClient, MilvusException
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from app.analysis.anomaly_detector import (
    CompositeAnomalyDetector,
    DuplicateTransactionRule,
    HighValueSpikeRule,
)
from app.analysis.categorizer import RuleBasedCategorizer
from app.api.dependencies import Container
from app.api.routes import router
from app.core.config import Settings
from app.core.exceptions import VelarError
from app.core.security import TokenService
from app.parsing.gpay_pdf_parser import GPayPdfParser
from app.parsing.reconciler import Reconciler
from app.rag.embeddings import OllamaEmbeddingProvider
from app.rag.explain_service import ExplainService
from app.rag.fallback import DeterministicExplainer
from app.rag.llm_provider import OllamaLLMProvider
from app.rag.prompt_guard import PromptGuard
from app.rag.vector_store import MilvusVectorStore
from app.repositories.mongo_repos import (
    MongoStatementRepository,
    MongoTransactionRepository,
    create_mongo_client,
)
from app.services.ingestion_service import IngestionService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    mongo = create_mongo_client(settings.mongo_uri)
    milvus = AsyncMilvusClient(uri=settings.milvus_uri)
    ollama = httpx.AsyncClient(base_url=settings.ollama_url)
    try:
        app.state.container = await _build_container(settings, mongo, milvus, ollama)
        yield
    finally:
        await ollama.aclose()
        await milvus.close()
        await mongo.close()


async def _build_container(
    settings: Settings,
    mongo: AsyncMongoClient,
    milvus: AsyncMilvusClient,
    ollama: httpx.AsyncClient,
) -> Container:
    """The one place that chooses concrete implementations."""
    database = mongo[settings.mongo_database]
    transactions = MongoTransactionRepository(database)
    await transactions.create_indexes()
    vectors = MilvusVectorStore(milvus, settings.milvus_collection, settings.embedding_dimension)
    await vectors.ensure_collection()
    embeddings = OllamaEmbeddingProvider(
        ollama,
        settings.embedding_model,
        settings.embedding_dimension,
        settings.embedding_timeout_seconds,
    )

    return Container(
        tokens=TokenService(settings),
        ingestion=IngestionService(
            parser=GPayPdfParser(),
            reconciler=Reconciler(),
            categorizer=RuleBasedCategorizer(),
            detector=CompositeAnomalyDetector([HighValueSpikeRule(), DuplicateTransactionRule()]),
            statements=MongoStatementRepository(database),
            transactions=transactions,
            embeddings=embeddings,
            vectors=vectors,
        ),
        explain=ExplainService(
            guard=PromptGuard(),
            embeddings=embeddings,
            vectors=vectors,
            transactions=transactions,
            llm=OllamaLLMProvider(ollama, settings.llm_model, settings.llm_timeout_seconds),
            fallback=DeterministicExplainer(),
            top_k=settings.top_k,
            min_score=settings.min_score,
        ),
        health_checks={
            "mongodb": lambda: mongo.admin.command("ping"),
            "milvus": milvus.list_collections,
        },
        max_upload_bytes=settings.max_upload_bytes,
    )


app = FastAPI(title="Velar", description="Transaction-intelligence platform", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(VelarError)
async def handle_known_error(_: Request, error: VelarError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status_code)


@app.exception_handler(PyMongoError)
@app.exception_handler(MilvusException)
async def handle_storage_error(_: Request, error: Exception) -> JSONResponse:
    logger.error("Storage failure", exc_info=error)
    return JSONResponse({"detail": "Storage is temporarily unavailable"}, status_code=503)
