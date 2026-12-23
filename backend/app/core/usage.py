"""Session API usage, latency, and estimated cost tracking."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.config import Settings


class StageLatency(BaseModel):
    """Per-stage latency measurements in milliseconds for a single turn."""

    audio_decode_ms: float = 0.0
    stt_ms: float = 0.0
    acoustic_ms: float = 0.0
    vocal_classifier_ms: float = 0.0
    behaviour_classifier_ms: float = 0.0
    dialogue_generation_ms: float = 0.0
    tts_ms: float = 0.0
    total_ms: float = 0.0


class UsageMetrics(BaseModel):
    """Cumulative usage and cost estimate for a single simulation session."""

    audio_seconds_submitted: float = 0.0
    classifier_input_tokens: int = 0
    classifier_output_tokens: int = 0
    classifier_reasoning_tokens: int = 0
    dialogue_input_tokens: int = 0
    dialogue_output_tokens: int = 0
    dialogue_reasoning_tokens: int = 0
    evaluator_input_tokens: int = 0
    evaluator_output_tokens: int = 0
    evaluator_reasoning_tokens: int = 0
    synthesized_characters: int = 0
    provider_retries: int = 0
    turn_latencies: list[StageLatency] = Field(default_factory=list)

    def estimate_cost_usd(self, settings: Settings) -> float:
        """Compute non-authoritative estimated USD cost from configured unit rates."""
        stt_cost = (self.audio_seconds_submitted / 3600.0) * settings.price_groq_stt_per_hour_usd
        cls_cost = (
            (self.classifier_input_tokens / 1_000_000.0) * settings.price_groq_classifier_in_per_1m_usd
            + (self.classifier_output_tokens / 1_000_000.0) * settings.price_groq_classifier_out_per_1m_usd
        )
        dlg_in = self.dialogue_input_tokens + self.evaluator_input_tokens
        dlg_out = self.dialogue_output_tokens + self.evaluator_output_tokens
        dlg_cost = (
            (dlg_in / 1_000_000.0) * settings.price_groq_dialogue_in_per_1m_usd
            + (dlg_out / 1_000_000.0) * settings.price_groq_dialogue_out_per_1m_usd
        )
        tts_cost = (
            (self.synthesized_characters / 1000.0) * settings.price_cartesia_per_1k_chars_usd
            if settings.tts_provider == "cartesia"
            else 0.0
        )
        return round(stt_cost + cls_cost + dlg_cost + tts_cost, 6)

    def latency_summary(self) -> dict[str, float]:
        if not self.turn_latencies:
            return {"median_ms": 0.0, "p95_ms": 0.0}
        totals = sorted(t.total_ms for t in self.turn_latencies)
        n = len(totals)
        mid = n // 2
        median = totals[mid] if n % 2 == 1 else (totals[mid - 1] + totals[mid]) / 2.0
        p95_idx = min(n - 1, int(round(0.95 * (n - 1))))
        return {"median_ms": round(median, 1), "p95_ms": round(totals[p95_idx], 1)}
