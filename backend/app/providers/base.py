"""Provider interfaces keeping simulation logic decoupled from external AI vendors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal, TypeVar

from pydantic import BaseModel

from app.core.schemas import AcousticFeatures, TranscriptResult, VocalExpressionResult

T = TypeVar("T", bound=BaseModel)


class ProviderError(RuntimeError):
    """Structured vendor/provider failure."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "",
        status_code: int | None = None,
        retryable: bool = False,
        quota_exhausted: bool = False,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable
        self.quota_exhausted = quota_exhausted


class LLMResult(BaseModel):
    """Typed LLM completion result including token accounting."""

    data: Any
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    retries: int = 0
    latency_ms: float = 0.0
    model: str = ""


class TTSResult(BaseModel):
    """Synthesized transient audio bytes with MIME metadata."""

    audio_bytes: bytes
    mime_type: str
    provider: str
    model: str
    characters: int
    latency_ms: float = 0.0


class SpeechToTextProvider(ABC):
    """Abstract speech-to-text provider."""

    name: str = "stt"

    @abstractmethod
    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str,
        mime_type: str,
        language: str = "en",
    ) -> TranscriptResult:
        """Transcribe an in-memory audio utterance."""


class TextToSpeechProvider(ABC):
    """Abstract text-to-speech provider."""

    name: str = "tts"

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        *,
        voice_role: Literal["margaret", "coach"] = "margaret",
        delivery_style: str | None = None,
    ) -> TTSResult:
        """Synthesize text into transient audio bytes."""


class LanguageModelProvider(ABC):
    """Abstract LLM provider supporting strict JSON-schema structured outputs."""

    name: str = "llm"

    @abstractmethod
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
        """Generate a validated structured JSON response."""


class VocalAnalysisProvider(ABC):
    """Abstract local/auxiliary vocal expression classifier."""

    name: str = "vocal_analysis"

    @abstractmethod
    async def analyze(
        self,
        waveform_16k: Any,
        *,
        sample_rate: int = 16000,
        acoustic_features: AcousticFeatures | None = None,
    ) -> VocalExpressionResult:
        """Analyze mono 16 kHz audio waveform and return coarse auxiliary scores."""
