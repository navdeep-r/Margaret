"""Environment-based application settings with startup validation."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_repo_root() -> Path:
    """Resolve repository root containing config/ directory."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "config" / "margaret.yaml").exists():
            return parent
    return here.parents[3]


REPO_ROOT = _find_repo_root()


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = False
    frontend_origin: str = "http://localhost:5173"
    developer_diagnostics: bool = False

    # Config paths
    config_dir: Path = Field(default_factory=lambda: REPO_ROOT / "config")
    prompts_dir: Path = Field(default_factory=lambda: REPO_ROOT / "backend" / "app" / "prompts")

    # Groq (STT, classifier, dialogue, evaluator, optional TTS fallback)
    groq_api_key: str = ""
    groq_stt_model: str = "whisper-large-v3-turbo"
    groq_classifier_model: str = "openai/gpt-oss-20b"
    groq_dialogue_model: str = "openai/gpt-oss-120b"
    groq_evaluator_model: str = "openai/gpt-oss-120b"

    # Text-to-Speech
    tts_provider: Literal["cartesia", "groq", "local_kokoro", "none"] = "cartesia"
    cartesia_api_key: str = ""
    cartesia_model: str = "sonic-3.6"
    margaret_voice_id: str = ""
    coach_voice_id: str = ""

    # Groq Orpheus English alternative TTS
    groq_tts_model: str = "canopylabs/orpheus-v1-english"
    groq_tts_voice: str = "diana"
    groq_coach_tts_voice: str = "hannah"

    # Optional local Kokoro-82M TTS
    kokoro_voice: str = "af_heart"
    kokoro_coach_voice: str = "af_bella"

    # Optional local vocal-expression classifier (SpeechBrain)
    vocal_analysis_enabled: bool = True
    vocal_analysis_device: Literal["cpu", "cuda"] = "cpu"
    vocal_analysis_revision: str = ""
    vocal_analysis_timeout_seconds: float = 8.0

    # Session and audio limits
    session_ttl_minutes: int = 30
    max_session_minutes: int = 10
    max_session_turns: int = 30
    max_audio_seconds: float = 60.0
    min_audio_seconds: float = 0.25
    max_audio_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Provider cost & safety controls
    allow_paid_fallback: bool = False
    provider_timeout_seconds: float = 20.0
    provider_max_retries: int = 2
    max_synth_chars_per_turn: int = 450
    max_classifier_output_tokens: int = 1500
    max_dialogue_output_tokens: int = 1500
    max_evaluator_output_tokens: int = 3000
    rate_limit_requests_per_minute: int = 30

    # Configurable non-authoritative unit prices for cost estimation (USD)
    price_groq_stt_per_hour_usd: float = 0.04
    price_groq_classifier_in_per_1m_usd: float = 0.075
    price_groq_classifier_out_per_1m_usd: float = 0.30
    price_groq_dialogue_in_per_1m_usd: float = 0.15
    price_groq_dialogue_out_per_1m_usd: float = 0.60
    price_cartesia_per_1k_chars_usd: float = 0.05

    def provider_availability(self) -> dict[str, dict[str, object]]:
        """Report provider configuration readiness without exposing any secrets."""
        groq_configured = bool(self.groq_api_key.strip())
        cartesia_configured = bool(self.cartesia_api_key.strip())
        margaret_voice_configured = bool(self.margaret_voice_id.strip())

        tts_ready = False
        tts_reason = ""
        if self.tts_provider == "cartesia":
            tts_ready = cartesia_configured and margaret_voice_configured
            if not cartesia_configured:
                tts_reason = "CARTESIA_API_KEY is not set."
            elif not margaret_voice_configured:
                tts_reason = "MARGARET_VOICE_ID is not set."
        elif self.tts_provider == "groq":
            tts_ready = groq_configured and bool(self.groq_tts_voice.strip())
            if not groq_configured:
                tts_reason = "GROQ_API_KEY is not set."
        elif self.tts_provider == "local_kokoro":
            tts_ready = True  # Checked lazily on import
            tts_reason = "Requires optional kokoro dependency."
        else:
            tts_ready = False
            tts_reason = "TTS_PROVIDER is set to 'none'."

        return {
            "stt": {
                "provider": "groq",
                "model": self.groq_stt_model,
                "configured": groq_configured,
                "reason": "" if groq_configured else "GROQ_API_KEY is not set.",
            },
            "classifier": {
                "provider": "groq",
                "model": self.groq_classifier_model,
                "configured": groq_configured,
                "reason": "" if groq_configured else "GROQ_API_KEY is not set.",
            },
            "dialogue": {
                "provider": "groq",
                "model": self.groq_dialogue_model,
                "configured": groq_configured,
                "reason": "" if groq_configured else "GROQ_API_KEY is not set.",
            },
            "evaluator": {
                "provider": "groq",
                "model": self.groq_evaluator_model,
                "configured": groq_configured,
                "reason": "" if groq_configured else "GROQ_API_KEY is not set.",
            },
            "tts": {
                "provider": self.tts_provider,
                "model": (
                    self.cartesia_model
                    if self.tts_provider == "cartesia"
                    else self.groq_tts_model
                    if self.tts_provider == "groq"
                    else "kokoro-82m"
                    if self.tts_provider == "local_kokoro"
                    else "disabled"
                ),
                "configured": tts_ready,
                "reason": tts_reason,
                "coach_voice_configured": bool(
                    self.coach_voice_id.strip()
                    if self.tts_provider == "cartesia"
                    else self.groq_coach_tts_voice.strip()
                ),
            },
            "vocal_analysis": {
                "provider": "speechbrain_local",
                "model": "speechbrain/emotion-recognition-wav2vec2-IEMOCAP",
                "enabled": self.vocal_analysis_enabled,
                "device": self.vocal_analysis_device,
                "revision": self.vocal_analysis_revision or "unpinned",
            },
        }
