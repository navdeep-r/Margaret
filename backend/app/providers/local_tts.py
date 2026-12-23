"""Optional local offline TTS adapter (Kokoro-82M) and disabled TTS adapter."""

from __future__ import annotations

import asyncio
import io
import time
from typing import Any, Literal

from app.providers.base import ProviderError, TextToSpeechProvider, TTSResult


class DisabledTTSProvider(TextToSpeechProvider):
    """Used when TTS_PROVIDER=none; returns explicit unavailable error without fabricating audio."""

    name = "none"

    async def synthesize(
        self,
        text: str,
        *,
        voice_role: Literal["margaret", "coach"] = "margaret",
        delivery_style: str | None = None,
    ) -> TTSResult:
        raise ProviderError(
            "Text-to-speech is disabled (TTS_PROVIDER=none).",
            provider=self.name,
        )


class KokoroLocalTTSProvider(TextToSpeechProvider):
    """Optional offline TTS via hexgrad/Kokoro-82M (requires optional kokoro + soundfile)."""

    name = "local_kokoro"

    def __init__(self, *, margaret_voice: str = "af_heart", coach_voice: str = "af_bella") -> None:
        self.margaret_voice = margaret_voice
        self.coach_voice = coach_voice
        self._pipeline: Any = None

    def _ensure_pipeline(self) -> Any:
        if self._pipeline is None:
            try:
                from kokoro import KPipeline
            except ImportError as exc:
                raise ProviderError(
                    "Kokoro-82M optional dependency is not installed. See backend/requirements-optional.txt.",
                    provider=self.name,
                ) from exc
            self._pipeline = KPipeline(lang_code="a")
        return self._pipeline

    def _run_sync(self, text: str, voice: str) -> bytes:
        import numpy as np
        import soundfile as sf

        pipe = self._ensure_pipeline()
        audio_segments = [audio for _gs, _ps, audio in pipe(text, voice=voice)]
        if not audio_segments:
            raise ProviderError("Kokoro-82M generated no audio.", provider=self.name)
        combined = np.concatenate(audio_segments).astype(np.float32)
        buf = io.BytesIO()
        sf.write(buf, combined, 24000, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    async def synthesize(
        self,
        text: str,
        *,
        voice_role: Literal["margaret", "coach"] = "margaret",
        delivery_style: str | None = None,
    ) -> TTSResult:
        t0 = time.perf_counter()
        voice = self.coach_voice if voice_role == "coach" else self.margaret_voice
        audio_bytes = await asyncio.to_thread(self._run_sync, text, voice)
        return TTSResult(
            audio_bytes=audio_bytes,
            mime_type="audio/wav",
            provider=self.name,
            model="kokoro-82m",
            characters=len(text),
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
        )
