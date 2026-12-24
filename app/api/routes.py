import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Response, UploadFile, status
from pydantic import BaseModel, Field

from app.api.dependencies import ApiKeyDep, ContainerDep, OwnerDep
from app.core.exceptions import FileTooLargeError
from app.domain.models import ExplainResponse, IngestionResult

logger = logging.getLogger(__name__)
router = APIRouter()

_HEALTH_TIMEOUT_SECONDS = 3


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ExplainRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.get("/health")
async def health(container: ContainerDep, response: Response) -> dict[str, str]:
    names = list(container.health_checks)
    results = await asyncio.gather(*(_is_up(n, container.health_checks[n]) for n in names))
    if not all(results):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {name: "up" if ok else "down" for name, ok in zip(names, results, strict=True)}


@router.post("/v1/auth/token")
async def create_token(container: ContainerDep, api_key: ApiKeyDep) -> TokenResponse:
    return TokenResponse(access_token=container.tokens.issue(api_key))


@router.post("/v1/statements/upload", status_code=status.HTTP_201_CREATED)
async def upload_statement(
    container: ContainerDep, owner_id: OwnerDep, file: UploadFile
) -> IngestionResult:
    pdf = await file.read(container.max_upload_bytes + 1)
    if len(pdf) > container.max_upload_bytes:
        raise FileTooLargeError(f"Files over {container.max_upload_bytes} bytes are not accepted")
    return await container.ingestion.ingest(owner_id, pdf)


@router.post("/v1/explain")
async def explain(
    container: ContainerDep, owner_id: OwnerDep, request: ExplainRequest
) -> ExplainResponse:
    return await container.explain.explain(owner_id, request.question)


async def _is_up(name: str, check: Callable[[], Awaitable[Any]]) -> bool:
    try:
        async with asyncio.timeout(_HEALTH_TIMEOUT_SECONDS):
            await check()
    except Exception:  # any failure at all means the dependency is down
        logger.warning("Health check failed: %s", name, exc_info=True)
        return False
    return True
