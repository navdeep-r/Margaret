"""Cartesia Sonic 3.6 Text-to-Speech provider using the official AsyncCartesia v3 SDK."""

from __future__ import annotations

import time
from typing import Any, Literal

from app.providers.base import ProviderError, TextToSpeechProvider, TTSResult

# Conservative mapping from Margaret's delivery style to Cartesia Sonic 3+ emotion hints.
_DELIVERY_TO_EMOTION: dict[str, str] = {
    "Calm": "calm",
    "Hesitant": "curious",
    "Guarded": "skeptical",
    "Reassured": "warm",
    "Firm": "determined",
    "Warm": "warm",
}


class CartesiaTTSProvider(TextToSpeechProvider):
    """Primary TTS provider using Cartesia sonic-3.6 via client.tts.generate()."""

    name = "cartesia"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "sonic-3.6",
        margaret_voice_id: str = "",
        coach_voice_id: str = "",
        timeout_seconds: float = 20.0,
        max_chars: int = 450,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.margaret_voice_id = margaret_voice_id.strip()
        self.coach_voice_id = coach_voice_id.strip()
        self.timeout_seconds = timeout_seconds
        self.max_chars = max_chars
        self._client: Any = None

    def _get_client(self) -> Any:
        if not self.api_key:
            raise ProviderError(
                "CARTESIA_API_KEY is not configured.",
                provider=self.name,
            )
        if self._client is None:
            from cartesia import AsyncCartesia

            self._client = AsyncCartesia(api_key=self.api_key, timeout=self.timeout_seconds)
        return self._client

    async def synthesize(
        self,
        text: str,
        *,
        voice_role: Literal["margaret", "coach"] = "margaret",
        delivery_style: str | None = None,
    ) -> TTSResult:
        cleaned = text.strip()
        if not cleaned:
            raise ProviderError("Cannot synthesize empty text.", provider=self.name)
        if len(cleaned) > self.max_chars:
            cleaned = cleaned[: self.max_chars].rsplit(" ", 1)[0] + "."

        voice_id = self.coach_voice_id if voice_role == "coach" else self.margaret_voice_id
        if not voice_id:
            var_name = "COACH_VOICE_ID" if voice_role == "coach" else "MARGARET_VOICE_ID"
            raise ProviderError(
                f"{var_name} is not configured for Cartesia TTS.",
                provider=self.name,
            )

        client = self._get_client()
        t0 = time.perf_counter()

        kwargs: dict[str, Any] = {
            "model_id": self.model,
            "transcript": cleaned,
            "voice": voice_id,
            "language": "en",
            "output_format": {
                "container": "wav",
                "encoding": "pcm_s16le",
                "sample_rate": 24000,
            },
        }
        # Only pass generation_config on Sonic 3+ models where documented.
        if self.model.startswith("sonic-3") and voice_role == "margaret" and delivery_style:
            emotion = _DELIVERY_TO_EMOTION.get(delivery_style)
            if emotion == "calm":
                kwargs["generation_config"] = {"emotion": "calm"}

        try:
            response = await client.tts.generate(**kwargs)
            audio_bytes = await response.read()
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            msg = str(exc)
            quota = status in (402, 429) or "credit" in msg.lower() or "quota" in msg.lower()
            raise ProviderError(
                f"Cartesia TTS failed: {msg}",
                provider=self.name,
                status_code=status,
                retryable=status in (500, 502, 503, 504),
                quota_exhausted=quota,
            ) from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return TTSResult(
            audio_bytes=audio_bytes,
            mime_type="audio/wav",
            provider=self.name,
            model=self.model,
            characters=len(cleaned),
            latency_ms=elapsed_ms,
        )
