"""Groq Whisper Speech-to-Text provider using the official AsyncGroq SDK."""

from __future__ import annotations

import time
from typing import Any

from app.core.schemas import TranscriptResult
from app.providers.base import ProviderError, SpeechToTextProvider


class GroqSTTProvider(SpeechToTextProvider):
    """Transcribes student audio via Groq whisper-large-v3-turbo (never fabricates confidence)."""

    name = "groq_whisper"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "whisper-large-v3-turbo",
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._client: Any = None

    def _get_client(self) -> Any:
        if not self.api_key:
            raise ProviderError(
                "GROQ_API_KEY is not configured for speech-to-text.",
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

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str,
        mime_type: str,
        language: str = "en",
    ) -> TranscriptResult:
        client = self._get_client()
        t0 = time.perf_counter()
        try:
            response = await client.audio.transcriptions.create(
                file=(filename or "utterance.webm", audio_bytes, mime_type or "audio/webm"),
                model=self.model,
                language=language,
                response_format="verbose_json",
                timestamp_granularities=["segment"],
                temperature=0.0,
            )
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            raise ProviderError(
                f"Groq Whisper transcription failed: {exc}",
                provider=self.name,
                status_code=status,
                retryable=status in (429, 500, 502, 503, 504),
                quota_exhausted=status == 429,
            ) from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        text = (getattr(response, "text", None) or "").strip()
        duration = getattr(response, "duration", None)
        raw_segments = getattr(response, "segments", None) or []
        segments: list[dict[str, Any]] = []
        for seg in raw_segments:
            if isinstance(seg, dict):
                segments.append(seg)
            else:
                segments.append(
                    {
                        "start": getattr(seg, "start", None),
                        "end": getattr(seg, "end", None),
                        "text": getattr(seg, "text", ""),
                        "no_speech_prob": getattr(seg, "no_speech_prob", None),
                    }
                )

        word_count = len(text.split()) if text else 0
        is_usable = bool(text and word_count > 0)
        quality_note = ""
        if not is_usable:
            quality_note = "Empty transcription returned."
        elif segments and all(
            isinstance(s.get("no_speech_prob"), (int, float)) and s["no_speech_prob"] > 0.85
            for s in segments
        ):
            is_usable = False
            quality_note = "High no-speech probability across all segments."

        return TranscriptResult(
            text=text,
            language=getattr(response, "language", language),
            duration_seconds=float(duration) if isinstance(duration, (int, float)) else None,
            segments=segments,
            word_count=word_count,
            provider=self.name,
            model=self.model,
            latency_ms=elapsed_ms,
            is_usable=is_usable,
            quality_note=quality_note,
        )
