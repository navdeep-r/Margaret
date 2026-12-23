"""Alternative Groq Orpheus English TTS provider (respects 200-char chunk limit)."""

from __future__ import annotations

import io
import re
import time
import wave
from typing import Any, Literal

from app.providers.base import ProviderError, TextToSpeechProvider, TTSResult

MAX_ORPHEUS_CHARS = 195


def split_for_orpheus(text: str, max_chars: int = MAX_ORPHEUS_CHARS) -> list[str]:
    """Split text safely at sentence/word boundaries to stay under Groq Orpheus's limit."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if len(sent) > max_chars:
            words = sent.split()
            for w in words:
                candidate = f"{current} {w}".strip() if current else w
                if len(candidate) <= max_chars:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    current = w[:max_chars]
        else:
            candidate = f"{current} {sent}".strip() if current else sent
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = sent
    if current:
        chunks.append(current)
    return chunks


def _concatenate_wavs(wav_chunks: list[bytes]) -> bytes:
    if len(wav_chunks) == 1:
        return wav_chunks[0]
    params = None
    frames: list[bytes] = []
    for data in wav_chunks:
        with wave.open(io.BytesIO(data), "rb") as wf:
            if params is None:
                params = wf.getparams()
            frames.append(wf.readframes(wf.getnframes()))
    if params is None:
        return b""
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setparams(params)
        for f in frames:
            wf.writeframes(f)
    return out.getvalue()


class GroqTTSProvider(TextToSpeechProvider):
    """Alternative TTS via Groq canopylabs/orpheus-v1-english."""

    name = "groq_orpheus"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "canopylabs/orpheus-v1-english",
        margaret_voice: str = "diana",
        coach_voice: str = "hannah",
        timeout_seconds: float = 20.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.margaret_voice = margaret_voice.strip() or "diana"
        self.coach_voice = coach_voice.strip() or "hannah"
        self.timeout_seconds = timeout_seconds
        self._client: Any = None

    def _get_client(self) -> Any:
        if not self.api_key:
            raise ProviderError(
                "GROQ_API_KEY is not configured for Groq Orpheus TTS.",
                provider=self.name,
            )
        if self._client is None:
            from groq import AsyncGroq

            self._client = AsyncGroq(api_key=self.api_key, timeout=self.timeout_seconds)
        return self._client

    async def synthesize(
        self,
        text: str,
        *,
        voice_role: Literal["margaret", "coach"] = "margaret",
        delivery_style: str | None = None,
    ) -> TTSResult:
        chunks = split_for_orpheus(text)
        if not chunks:
            raise ProviderError("Cannot synthesize empty text.", provider=self.name)

        voice = self.coach_voice if voice_role == "coach" else self.margaret_voice
        client = self._get_client()
        t0 = time.perf_counter()
        wav_parts: list[bytes] = []

        try:
            for chunk in chunks:
                response = await client.audio.speech.create(
                    model=self.model,
                    voice=voice,
                    input=chunk,
                    response_format="wav",
                )
                wav_parts.append(response.read())
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            raise ProviderError(
                f"Groq Orpheus TTS failed: {exc}",
                provider=self.name,
                status_code=status,
                quota_exhausted=status == 429,
                retryable=status in (500, 502, 503, 504),
            ) from exc

        audio_bytes = _concatenate_wavs(wav_parts)
        return TTSResult(
            audio_bytes=audio_bytes,
            mime_type="audio/wav",
            provider=self.name,
            model=self.model,
            characters=sum(len(c) for c in chunks),
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
        )
