import asyncio
from abc import ABC, abstractmethod

import httpx

from app.core.exceptions import LLMError

# Small models can repeat themselves without end, so the answer length is capped.
_MAX_ANSWER_TOKENS = 300


class LLMProvider(ABC):
    @abstractmethod
    async def generate(self, system: str, prompt: str) -> str:
        """Raise LLMError if no usable answer arrives in time."""


class OllamaLLMProvider(LLMProvider):
    def __init__(self, client: httpx.AsyncClient, model: str, timeout_seconds: float) -> None:
        self._client = client
        self._model = model
        self._timeout_seconds = timeout_seconds

    async def generate(self, system: str, prompt: str) -> str:
        body = {
            "model": self._model,
            "system": system,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0, "num_predict": _MAX_ANSWER_TOKENS},
        }
        try:
            # One deadline for the whole call. httpx's own timeout restarts with every read.
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.post("/api/generate", json=body, timeout=None)
            response.raise_for_status()
            reply = response.json()
            answer = reply["response"].strip()
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError) as error:
            raise LLMError("The language model is unavailable") from error
        if not answer or reply.get("done_reason") == "length":
            raise LLMError("The language model returned an empty or unfinished answer")
        return answer
