from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx


class AIProviderError(Exception):
    """Raised when the external LLM provider fails, times out, or returns invalid output."""


class AIProvider(ABC):
    """Provider-independent interface for structured wireless diagnostics AI."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier for the provider."""

    @abstractmethod
    async def generate_json_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, str]:
        """Return (raw_json_text, model_name)."""


class GroqProvider(AIProvider):
    """Async Groq chat-completions client using OpenAI-compatible JSON mode."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.groq.com/openai/v1",
        timeout_seconds: float = 15.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._injected_client = http_client

    @property
    def provider_name(self) -> str:
        return "groq"

    async def generate_json_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, str]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self._model,
            "temperature": 0.2,
            "max_tokens": 900,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        url = f"{self._base_url}/chat/completions"

        try:
            if self._injected_client is not None:
                resp = await self._injected_client.post(
                    url, headers=headers, json=payload, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AIProviderError(f"Groq request timed out after {self._timeout:.1f}s.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Groq HTTP transport error: {exc}") from exc

        if resp.status_code == 429:
            raise AIProviderError("Groq API rate limit exceeded (HTTP 429).")
        if resp.status_code >= 400:
            raise AIProviderError(f"Groq API returned HTTP {resp.status_code}.")

        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise AIProviderError("Groq returned empty message content.")
            return content, str(data.get("model") or self._model)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Unexpected Groq response structure.") from exc
