"""Groq LLM provider using strict JSON-schema structured outputs via AsyncGroq."""

from __future__ import annotations

import json
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.providers.base import LanguageModelProvider, LLMResult, ProviderError

T = TypeVar("T", bound=BaseModel)


class GroqLLMProvider(LanguageModelProvider):
    """Structured-output LLM provider backed by Groq (gpt-oss-20b / gpt-oss-120b)."""

    name = "groq_llm"

    def __init__(
        self,
        *,
        api_key: str,
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._client: Any = None

    def _get_client(self) -> Any:
        if not self.api_key:
            raise ProviderError(
                "GROQ_API_KEY is not configured for language model inference.",
                provider=self.name,
            )
        if self._client is None:
            from groq import AsyncGroq

            self._client = AsyncGroq(
                api_key=self.api_key,
                timeout=self.timeout_seconds,
                max_retries=self.max_retries,
            )
        return self._client

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
        response_model: type[T],
        max_tokens: int = 500,
        temperature: float = 0.2,
    ) -> LLMResult:
        client = self._get_client()
        t0 = time.perf_counter()

        request_kwargs: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": json_schema,
                },
            },
            "temperature": temperature,
            "max_completion_tokens": max_tokens,
        }
        # gpt-oss reasoning models consume completion tokens for internal reasoning.
        # Keep effort low for fast voice-turn latency and to avoid starving JSON output.
        if "gpt-oss" in model.lower():
            request_kwargs["reasoning_effort"] = "low"

        try:
            completion = await client.chat.completions.create(**request_kwargs)
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            raise ProviderError(
                f"Groq LLM request ({model}) failed: {exc}",
                provider=self.name,
                status_code=status,
                retryable=status in (429, 500, 502, 503, 504),
                quota_exhausted=status == 429,
            ) from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        content = ""
        if completion.choices and completion.choices[0].message:
            content = completion.choices[0].message.content or ""

        if not content.strip():
            raise ProviderError(
                f"Groq LLM ({model}) returned an empty response.",
                provider=self.name,
            )

        try:
            parsed = json.loads(content)
            validated = response_model.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ProviderError(
                f"Groq LLM ({model}) returned invalid structured output: {exc}",
                provider=self.name,
            ) from exc

        usage = getattr(completion, "usage", None)
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        details = getattr(usage, "completion_tokens_details", None)
        reasoning_tokens = int(getattr(details, "reasoning_tokens", 0) or 0) if details else 0

        return LLMResult(
            data=validated,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            reasoning_tokens=reasoning_tokens,
            latency_ms=elapsed_ms,
            model=model,
        )
