from functools import cached_property

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_database: str = "velar"

    milvus_uri: str = "http://localhost:19530"
    milvus_collection: str = "transactions"

    ollama_url: str = "http://localhost:11434"
    embedding_model: str = "nomic-embed-text"
    embedding_dimension: int = 768
    embedding_timeout_seconds: float = 30
    llm_model: str = "llama3.2:3b"
    llm_timeout_seconds: float = 20

    # Similarity scores are model-specific: revisit min_score when embedding_model changes.
    top_k: int = Field(default=20, ge=1, le=100)
    min_score: float = Field(default=0.55, ge=0, le=1)

    max_upload_bytes: int = 10 * 1024 * 1024

    # "key:owner" pairs separated by commas.
    api_keys: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_ttl_minutes: int = 30

    @field_validator("api_keys")
    @classmethod
    def _check_api_keys(cls, value: SecretStr) -> SecretStr:
        for pair in value.get_secret_value().split(","):
            key, separator, owner = pair.strip().partition(":")
            if not (len(key) >= 16 and separator and owner):
                raise ValueError("API_KEYS needs key:owner pairs with keys of 16+ characters")
        return value

    @cached_property
    def owners_by_key(self) -> dict[str, str]:
        pairs = (
            pair.strip().partition(":") for pair in self.api_keys.get_secret_value().split(",")
        )
        return {key: owner for key, _, owner in pairs}
