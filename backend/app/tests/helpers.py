"""Deterministic fake providers and WAV helpers for offline tests (zero live API calls)."""

from __future__ import annotations

import io
import wave
from typing import Any, Literal

import numpy as np

from app.core.schemas import (
    AcousticFeatures,
    TranscriptResult,
    VocalExpressionResult,
)
from app.providers.base import (
    LanguageModelProvider,
    LLMResult,
    ProviderError,
    SpeechToTextProvider,
    TextToSpeechProvider,
    TTSResult,
    VocalAnalysisProvider,
)


def make_test_wav(
    *,
    duration_s: float = 1.6,
    amplitude: float = 0.25,
    syllables: int = 6,
    syllable_s: float = 0.16,
    pause_s: float = 0.12,
    f0_hz: float = 175.0,
    clip: bool = False,
    sample_rate: int = 16000,
) -> bytes:
    """Create deterministic synthetic speech-like PCM WAV in memory."""
    segs: list[np.ndarray] = [np.zeros(int(sample_rate * 0.1), dtype=np.float32)]
    for i in range(syllables):
        n = int(sample_rate * syllable_s)
        t = np.linspace(0.0, syllable_s, n, endpoint=False)
        sig = (
            0.6 * np.sin(2.0 * np.pi * f0_hz * t)
            + 0.25 * np.sin(2.0 * np.pi * 2.0 * f0_hz * t)
            + 0.15 * np.sin(2.0 * np.pi * 3.0 * f0_hz * t)
        )
        segs.append((sig * np.hanning(n) * amplitude).astype(np.float32))
        gap = pause_s * (1.8 if i == syllables // 2 - 1 else 1.0)
        segs.append(np.zeros(int(sample_rate * gap), dtype=np.float32))
    segs.append(np.zeros(int(sample_rate * 0.1), dtype=np.float32))
    audio = np.concatenate(segs)
    if clip:
        audio = np.clip(audio * 5.0, -1.0, 1.0)
    else:
        audio = np.clip(audio, -1.0, 1.0)
    pcm = (audio * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


class FakeSTTProvider(SpeechToTextProvider):
    name = "fake_stt"

    def __init__(self, text: str = "Good morning Margaret, take your time.", usable: bool = True, delay_s: float = 0.0) -> None:
        self.text = text
        self.usable = usable
        self.delay_s = delay_s
        self.calls = 0

    async def transcribe(self, audio_bytes: bytes, *, filename: str, mime_type: str, language: str = "en") -> TranscriptResult:
        import asyncio

        self.calls += 1
        if self.delay_s > 0:
            await asyncio.sleep(self.delay_s)
        return TranscriptResult(
            text=self.text,
            language=language,
            duration_seconds=1.5,
            word_count=len(self.text.split()) if self.text.strip() else 0,
            provider=self.name,
            model="fake-whisper",
            latency_ms=5.0,
            is_usable=self.usable and bool(self.text.strip()),
        )


class FakeTTSProvider(TextToSpeechProvider):
    name = "fake_tts"

    def __init__(self, fail: bool = False, quota_exhausted: bool = False) -> None:
        self.fail = fail
        self.quota_exhausted = quota_exhausted
        self.calls: list[tuple[str, str]] = []

    async def synthesize(
        self,
        text: str,
        *,
        voice_role: Literal["margaret", "coach"] = "margaret",
        delivery_style: str | None = None,
    ) -> TTSResult:
        self.calls.append((voice_role, text))
        if self.fail:
            raise ProviderError(
                "Simulated TTS credit exhaustion." if self.quota_exhausted else "Simulated TTS failure.",
                provider="cartesia",
                status_code=402 if self.quota_exhausted else 503,
                quota_exhausted=self.quota_exhausted,
            )
        return TTSResult(
            audio_bytes=make_test_wav(syllables=2, syllable_s=0.1, pause_s=0.05),
            mime_type="audio/wav",
            provider=self.name,
            model="fake-sonic",
            characters=len(text),
            latency_ms=4.0,
        )


class FakeLLMProvider(LanguageModelProvider):
    name = "fake_llm"

    def __init__(self, handlers: dict[str, Any] | None = None, delay_s: float = 0.0) -> None:
        self.handlers = handlers or {}
        self.delay_s = delay_s
        self.calls: list[str] = []

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
        response_model: type[Any],
        max_tokens: int = 500,
        temperature: float = 0.2,
    ) -> LLMResult:
        import asyncio

        self.calls.append(schema_name)
        if self.delay_s > 0:
            await asyncio.sleep(self.delay_s)

        handler = self.handlers.get(schema_name)
        if isinstance(handler, Exception):
            raise handler
        if callable(handler):
            value = handler(user_prompt)
            if isinstance(value, Exception):
                raise value
        elif handler is not None:
            value = handler
        else:
            raise ProviderError(f"No fake handler for schema {schema_name}", provider=self.name)

        validated = response_model.model_validate(value)
        return LLMResult(
            data=validated,
            input_tokens=100,
            output_tokens=40,
            latency_ms=6.0,
            model=model,
        )


class FakeVocalProvider(VocalAnalysisProvider):
    name = "fake_vocal"

    def __init__(self, available: bool = False) -> None:
        self.available = available

    async def analyze(
        self,
        waveform_16k: Any,
        *,
        sample_rate: int = 16000,
        acoustic_features: AcousticFeatures | None = None,
    ) -> VocalExpressionResult:
        if not self.available:
            return VocalExpressionResult(
                available=False,
                degraded_mode=True,
                reason="Test degraded mode.",
            )
        return VocalExpressionResult(
            available=True,
            degraded_mode=False,
            top_label="neu",
            scores={"neu": 0.72, "ang": 0.08, "hap": 0.12, "sad": 0.08},
            latency_ms=3.0,
        )
