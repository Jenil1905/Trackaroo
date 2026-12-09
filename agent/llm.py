"""Async REST adapters for the free-tier text generation models."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import monotonic
from typing import Any

import httpx

from .extraction import RESPONSE_SCHEMA, SYSTEM_PROMPT


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    model: str
    api_key: str = field(repr=False)


@dataclass
class AttemptUsage:
    prompt: int | None = None
    completion: int | None = None
    total: int | None = None

    def record(self, prompt: Any, completion: Any, total: Any) -> None:
        def count(value: Any) -> int | None:
            return value if type(value) is int and value >= 0 else None

        self.prompt, self.completion = count(prompt), count(completion)
        total = self.total = count(total)
        if total is not None:
            if self.prompt is None and self.completion is not None and total >= self.completion:
                self.prompt = total - self.completion
            elif self.completion is None and self.prompt is not None and total >= self.prompt:
                self.completion = total - self.prompt


class ProviderError(Exception):
    def __init__(self, kind: str, *, retryable: bool = False, delay: float = 0.5):
        super().__init__(kind)
        self.kind = kind
        self.retryable = retryable
        self.delay = delay


def retry_delay(header: str | None) -> float:
    if header:
        try:
            return max(0.0, float(int(header)))
        except (ValueError, OverflowError):
            try:
                return max(0.0, (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return 0.5


class LLMProvider:
    models: set[str]

    def __init__(self, config: ProviderConfig, client: httpx.AsyncClient):
        self.config = config
        self.client = client
        self._retry_at = 0.0

    @property
    def rate_limited(self) -> bool:
        return monotonic() < self._retry_at

    def request(self, conversation: str) -> tuple[str, dict[str, str], dict[str, Any]]:
        raise NotImplementedError

    def read_usage(self, body: dict[str, Any], usage: AttemptUsage) -> None:
        raise NotImplementedError

    def read_content(self, body: dict[str, Any]) -> str:
        raise NotImplementedError

    async def extract(self, conversation: str, usage: AttemptUsage, *, repair_schema: bool = False) -> str:
        url, headers, payload = self.request(conversation)
        if repair_schema and isinstance(self, Groq):
            payload["messages"][0]["content"] += (
                "\nThe previous generation failed the JSON schema. Regenerate one object. Include every required "
                "property, copy enum spellings exactly, use JSON null for missing nullable fields and an array "
                "of strings for evidence. Omit markdown, comments and extra properties."
            )
        try:
            async with asyncio.timeout(20):
                response = await self.client.post(url, headers=headers, json=payload, timeout=18.0)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ProviderError("timeout", retryable=True) from exc
        except httpx.RequestError as exc:
            raise ProviderError("transport", retryable=True) from exc

        try:
            body = response.json()
        except (ValueError, RecursionError):
            body = None
        if isinstance(body, dict):
            self.read_usage(body, usage)
        status = response.status_code
        if status in (401, 403):
            raise ProviderError("authentication")
        # Gemini can return INVALID_ARGUMENT with a structured invalid-key reason.
        if status == 400 and isinstance(body, dict) and isinstance(body.get("error"), dict):
            if isinstance(self, Groq) and body["error"].get("code") == "json_validate_failed":
                raise ProviderError("json_validate_failed")
            details = body["error"].get("details")
            if isinstance(details, list) and any(
                isinstance(item, dict) and item.get("reason") == "API_KEY_INVALID" for item in details
            ):
                raise ProviderError("authentication")
        if status == 429 or 500 <= status < 600:
            kind = "rate_limit" if status == 429 else "upstream"
            delay = retry_delay(response.headers.get("retry-after"))
            if status == 429:
                self._retry_at = max(self._retry_at, monotonic() + delay)
            raise ProviderError(kind, retryable=True, delay=delay)
        if status != 200:
            raise ProviderError("request_rejected")
        if not isinstance(body, dict):
            raise ProviderError("malformed_response")
        try:
            return self.read_content(body)
        except (IndexError, KeyError, TypeError, AttributeError) as exc:
            raise ProviderError("malformed_response") from exc


class Groq(LLMProvider):
    models = {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}

    def request(self, conversation: str) -> tuple[str, dict[str, str], dict[str, Any]]:
        return "https://api.groq.com/openai/v1/chat/completions", {
            "Authorization": f"Bearer {self.config.api_key}"
        }, {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": conversation},
            ],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "service_desk_extraction", "strict": True, "schema": RESPONSE_SCHEMA,
            }},
            "reasoning_effort": "low",
            "max_completion_tokens": 1600,
        }

    def read_usage(self, body: dict[str, Any], usage: AttemptUsage) -> None:
        meta = body.get("usage")
        if isinstance(meta, dict):
            usage.record(meta.get("prompt_tokens"), meta.get("completion_tokens"), meta.get("total_tokens"))

    def read_content(self, body: dict[str, Any]) -> str:
        choice = body["choices"][0]
        text = choice["message"]["content"]
        if choice.get("finish_reason") != "stop" or not isinstance(text, str):
            raise ProviderError("incomplete_response")
        return text


class Gemini(LLMProvider):
    models = {"gemini-3.1-flash-lite"}

    def request(self, conversation: str) -> tuple[str, dict[str, str], dict[str, Any]]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.config.model}:generateContent"
        return url, {"x-goog-api-key": self.config.api_key}, {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": conversation}]}],
            "generationConfig": {
                "responseMimeType": "application/json", "responseJsonSchema": RESPONSE_SCHEMA,
                "maxOutputTokens": 1600,
            },
        }

    def read_usage(self, body: dict[str, Any], usage: AttemptUsage) -> None:
        meta = body.get("usageMetadata")
        if isinstance(meta, dict):
            prompt = meta.get("promptTokenCount")
            total = meta.get("totalTokenCount")
            candidates = meta.get("candidatesTokenCount")
            thoughts = meta.get("thoughtsTokenCount", 0)
            completion = None
            if type(total) is int and type(prompt) is int and total >= prompt >= 0:
                # No tools are sent. The difference includes generated thinking tokens.
                completion = total - prompt
            elif type(candidates) is int and type(thoughts) is int and min(candidates, thoughts) >= 0:
                completion = candidates + thoughts
            usage.record(prompt, completion, total)

    def read_content(self, body: dict[str, Any]) -> str:
        candidate = body["candidates"][0]
        if candidate.get("finishReason") != "STOP":
            raise ProviderError("incomplete_response")
        return "".join(part["text"] for part in candidate["content"]["parts"] if not part.get("thought"))


def make_provider(config: ProviderConfig, client: httpx.AsyncClient) -> LLMProvider | None:
    if not any((config.provider, config.model, config.api_key)):
        return None
    adapter = {"groq": Groq, "gemini": Gemini}.get(config.provider.strip().lower())
    if adapter is None or config.model not in adapter.models or not config.api_key.strip():
        raise ValueError("Set LLM_PROVIDER, an allowed free-tier LLM_MODEL, and LLM_API_KEY together")
    return adapter(config, client)
