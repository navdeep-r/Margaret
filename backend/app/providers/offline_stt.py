"""Optional offline Speech-to-Text provider using Faster Whisper (not required for MVP)."""

from __future__ import annotations

import asyncio
import io
import time
from typing import Any

from app.core.schemas import TranscriptResult
from app.providers.base import ProviderError, SpeechToTextProvider


class FasterWhisperSTTProvider(SpeechToTextProvider):
    """Optional local STT adapter backed by faster-whisper."""

    name = "faster_whisper_local"

    def __init__(self, *, model_size: str = "base.en", device: str = "cpu") -> None:
        self.model_size = model_size
        self.device = device
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise ProviderError(
                    "faster-whisper is not installed. See backend/requirements-optional.txt.",
                    provider=self.name,
                ) from exc
            self._model = WhisperModel(self.model_size, device=self.device, compute_type="int8")
        return self._model

    def _run_sync(self, audio_bytes: bytes, language: str) -> TranscriptResult:
        t0 = time.perf_counter()
        model = self._ensure_model()
        segments_iter, info = model.transcribe(io.BytesIO(audio_bytes), language=language, vad_filter=True)
        segs = list(segments_iter)
        text = " ".join(s.text.strip() for s in segs if s.text.strip()).strip()
        return TranscriptResult(
            text=text,
            language=getattr(info, "language", language),
            duration_seconds=getattr(info, "duration", None),
            word_count=len(text.split()) if text else 0,
            provider=self.name,
            model=self.model_size,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
            is_usable=bool(text),
        )

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str,
        mime_type: str,
        language: str = "en",
    ) -> TranscriptResult:
        return await asyncio.to_thread(self._run_sync, audio_bytes, language)
