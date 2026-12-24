from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader, HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials

from app.core.security import TokenService
from app.rag.explain_service import ExplainService
from app.services.ingestion_service import IngestionService


@dataclass(frozen=True)
class Container:
    """The wired-up services shared by every request."""

    tokens: TokenService
    ingestion: IngestionService
    explain: ExplainService
    health_checks: Mapping[str, Callable[[], Awaitable[Any]]]
    max_upload_bytes: int


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]
ApiKeyDep = Annotated[str, Depends(APIKeyHeader(name="X-API-Key"))]
BearerDep = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]


def get_owner_id(container: ContainerDep, credentials: BearerDep) -> str:
    return container.tokens.verify(credentials.credentials)


OwnerDep = Annotated[str, Depends(get_owner_id)]
