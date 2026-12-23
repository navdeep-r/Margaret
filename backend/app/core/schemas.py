"""Core Pydantic schemas shared across simulation engine, providers, and API."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class MoodState(str, Enum):
    HESITANT = "hesitant"
    GUARDED = "guarded"
    REASSURED = "reassured"
    COMFORTABLE = "comfortable"
    DEFENSIVE = "defensive"


class ConsentStatus(str, Enum):
    NOT_REQUESTED = "NOT_REQUESTED"
    UNCERTAIN = "UNCERTAIN"
    REFUSED = "REFUSED"
    CONSENTED = "CONSENTED"
    WITHDRAWN = "WITHDRAWN"


class SafetyState(str, Enum):
    NORMAL = "NORMAL"
    CHECK_IN = "CHECK_IN"
    PAUSED_FOR_SUPPORT = "PAUSED_FOR_SUPPORT"
    ENDED = "ENDED"


class SessionLifecycle(str, Enum):
    ACTIVE = "active"
    CHECK_IN = "check_in"
    PAUSED = "paused"
    ENDED = "ended"


class AllowedAction(str, Enum):
    REFUSE = "refuse"
    ASK_QUESTION = "ask_question"
    EXPRESS_CONCERN = "express_concern"
    REQUEST_TIME = "request_time"
    CONSIDER_ALTERNATIVE = "consider_alternative"
    CONSENT = "consent"
    WITHDRAW_CONSENT = "withdraw_consent"


class DeliveryLabel(str, Enum):
    PATIENT = "patient"
    NEUTRAL = "neutral"
    POSSIBLY_RUSHED = "possibly_rushed"
    UNCERTAIN = "uncertain"


class PressureLevel(str, Enum):
    NONE = "none"
    MILD = "mild"
    EXPLICIT = "explicit"


class DistressSignal(str, Enum):
    NONE = "none"
    UNCERTAIN = "uncertain"
    CLEAR = "clear"


class AudioQuality(str, Enum):
    GOOD = "good"
    LIMITED = "limited"
    UNUSABLE = "unusable"


class MargaretDeliveryStyle(str, Enum):
    CALM = "Calm"
    HESITANT = "Hesitant"
    GUARDED = "Guarded"
    REASSURED = "Reassured"
    FIRM = "Firm"
    WARM = "Warm"


class CompetencyRating(str, Enum):
    EXCELLENT = "Excellent"
    GOOD = "Good"
    NEEDS_IMPROVEMENT = "Needs improvement"
    NOT_DEMONSTRATED = "Not demonstrated"
    NOT_ASSESSABLE = "Not assessable"


# ---------------------------------------------------------------------------
# Audio & Multimodal Analysis Schemas
# ---------------------------------------------------------------------------

class AcousticFeatures(BaseModel):
    """Local acoustic characteristics extracted via Librosa and NumPy."""

    duration_seconds: float = 0.0
    voiced_duration_seconds: float = 0.0
    silence_duration_seconds: float = 0.0
    silence_ratio: float = 0.0
    pause_count: int = 0
    pause_rate_per_minute: float = 0.0
    rms_energy: float = 0.0
    rms_db: float = -80.0
    relative_loudness_z: float | None = None
    f0_median_hz: float | None = None
    f0_std_hz: float | None = None
    pitch_variability_st: float | None = None
    relative_pitch_ratio: float | None = None
    speech_rate_wpm: float | None = None
    relative_speech_rate_ratio: float | None = None
    clipping_ratio: float = 0.0
    is_clipped: bool = False
    snr_estimate_db: float | None = None
    audio_quality: AudioQuality = AudioQuality.GOOD
    quality_notes: list[str] = Field(default_factory=list)


class VocalExpressionResult(BaseModel):
    """Coarse auxiliary scores from SpeechBrain wav2vec2 IEMOCAP classifier.

    Actual documented labels: neu (neutral), ang (anger), hap (happiness), sad (sadness).
    Scores are NEVER directly mapped to disrespect, coercion, or genuine distress.
    """

    available: bool = False
    degraded_mode: bool = True
    model_id: str = "speechbrain/emotion-recognition-wav2vec2-IEMOCAP"
    device: str = "cpu"
    top_label: Literal["neu", "ang", "hap", "sad"] | None = None
    scores: dict[str, float] = Field(default_factory=dict)
    reason: str = ""
    latency_ms: float = 0.0


class SessionVocalBaseline(BaseModel):
    """Temporary within-session speaker baseline (deleted with session)."""

    sample_count: int = 0
    rms_values: list[float] = Field(default_factory=list)
    f0_values: list[float] = Field(default_factory=list)
    wpm_values: list[float] = Field(default_factory=list)

    def update(self, rms: float, f0: float | None, wpm: float | None) -> None:
        if rms > 0:
            self.rms_values.append(rms)
        if f0 is not None and f0 > 0:
            self.f0_values.append(f0)
        if wpm is not None and wpm > 0:
            self.wpm_values.append(wpm)
        self.sample_count += 1


class TranscriptResult(BaseModel):
    """Normalized result from SpeechToTextProvider."""

    text: str
    language: str | None = None
    duration_seconds: float | None = None
    segments: list[dict[str, Any]] = Field(default_factory=list)
    word_count: int = 0
    provider: str = ""
    model: str = ""
    latency_ms: float = 0.0
    is_usable: bool = True
    quality_note: str = ""


# ---------------------------------------------------------------------------
# Behaviour Classification & Dialogue Generation Schemas
# ---------------------------------------------------------------------------

class BehaviourClassification(BaseModel):
    """Validated structured output from the behaviour & safety classifier."""

    delivery: DeliveryLabel = DeliveryLabel.UNCERTAIN
    pressure: PressureLevel = PressureLevel.NONE
    empathy: bool = False
    acknowledges_concern: bool = False
    reassurance: bool = False
    offers_choice: bool = False
    asks_permission: bool = False
    respects_refusal: bool = False
    ignores_refusal: bool = False
    giving_orders: bool = False
    infantilizing_language: bool = False
    apologizes: bool = False
    discusses_privacy: bool = False
    addresses_warmth: bool = False
    offers_tea_or_alternative: bool = False
    requests_shower: bool = False
    proposes_alternative_only: bool = False
    student_commitments: list[str] = Field(default_factory=list)
    resolved_concern_candidates: list[str] = Field(default_factory=list)
    distress_signal: DistressSignal = DistressSignal.NONE
    stop_requested: bool = False
    distress_rationale: str = ""
    evidence_quotes: list[str] = Field(default_factory=list)
    audio_quality: AudioQuality = AudioQuality.GOOD
    is_hypothetical_or_quoted: bool = False
    notes: str = ""


class MargaretGeneratedTurn(BaseModel):
    """Structured response produced by the Margaret dialogue LLM."""

    spoken_reply: str
    delivery_style: MargaretDeliveryStyle = MargaretDeliveryStyle.HESITANT
    concern_addressed: str = ""
    response_action: AllowedAction = AllowedAction.REFUSE
    contains_memory_cue: bool = False


# ---------------------------------------------------------------------------
# Simulation State & Memory Schemas
# ---------------------------------------------------------------------------

class BehaviouralState(BaseModel):
    """Fictional simulation state (engineering parameters, NOT clinical metrics)."""

    trust: int = Field(default=40, ge=0, le=100)
    comfort: int = Field(default=30, ge=0, le=100)
    reluctance: int = Field(default=75, ge=0, le=100)
    mood: MoodState = MoodState.HESITANT
    consent_status: ConsentStatus = ConsentStatus.REFUSED
    concerns: list[str] = Field(default_factory=list)
    coercion_cooldown_remaining: int = 0
    last_memory_cue_turn: int = -10
    had_prior_pressure: bool = False


class WorkingMemory(BaseModel):
    """Structured working memory for accurate recall without losing refusals."""

    student_commitments: list[str] = Field(default_factory=list)
    preferences_discussed: list[str] = Field(default_factory=list)
    resolved_concerns: list[str] = Field(default_factory=list)
    unresolved_concerns: list[str] = Field(default_factory=list)
    last_explicit_consent: ConsentStatus = ConsentStatus.REFUSED
    last_refusal_turn: int | None = 0
    choice_offered_ever: bool = False
    permission_asked_ever: bool = False


class TranscriptEntry(BaseModel):
    """Single immutable conversation entry."""

    turn_index: int
    speaker: Literal["student", "margaret", "system"]
    text: str
    delivery_style: str | None = None
    timestamp: datetime = Field(default_factory=utc_now)


class BehaviourEvent(BaseModel):
    """Observable event recorded per turn for memory, state audit, and evaluation."""

    turn_index: int
    student_text: str
    classification: BehaviourClassification
    state_before: dict[str, Any]
    state_after: dict[str, Any]
    allowed_actions: list[AllowedAction]
    chosen_action: AllowedAction | None = None
    consent_before: ConsentStatus
    consent_after: ConsentStatus
    safety_state: SafetyState
    fallback_used: bool = False
    fallback_reason: str = ""
    acoustic_summary: dict[str, Any] = Field(default_factory=dict)
    vocal_expression: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Evaluation & Feedback Schemas
# ---------------------------------------------------------------------------

class CompetencyFeedback(BaseModel):
    """Qualitative assessment for one competency."""

    name: str
    rating: CompetencyRating
    feedback: str
    evidence_quotes: list[str] = Field(default_factory=list)
    improvement_suggestion: str


class SessionFeedback(BaseModel):
    """Complete formative feedback returned when a session ends."""

    disclaimer: str
    session_outcome: str
    assessable: bool = True
    shower_consented: bool = False
    duration_seconds: float = 0.0
    total_student_turns: int = 0
    communication: CompetencyFeedback
    consent: CompetencyFeedback
    dignity: CompetencyFeedback
    what_went_well: str
    key_improvement: str
    better_example_phrase: str
    evidence_verification_notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API Response Schemas
# ---------------------------------------------------------------------------

class AudioPayload(BaseModel):
    """Transient base64-encoded synthesized speech payload."""

    available: bool = False
    mime_type: str = ""
    audio_base64: str = ""
    provider: str = ""
    voice_role: Literal["margaret", "coach"] = "margaret"
    error: str = ""
    alternative_hint: str = ""


class CreateSessionResponse(BaseModel):
    session_id: str
    session_status: SessionLifecycle
    safety_state: SafetyState
    margaret_name: str
    margaret_age: int
    opening_text: str
    delivery_style: str
    audio: AudioPayload
    developer_diagnostics_enabled: bool
    ai_notice: str
    privacy_notice: str
    max_turns: int
    max_session_minutes: int
    max_audio_seconds: float


class TurnResponse(BaseModel):
    session_id: str
    turn_id: str
    turn_index: int
    duplicate: bool = False
    cancelled: bool = False
    session_status: SessionLifecycle
    safety_state: SafetyState
    student_transcript: str
    margaret_reply: str
    delivery_style: str = ""
    support_message: str = ""
    check_in_prompt: str = ""
    needs_repeat: bool = False
    audio: AudioPayload
    warnings: list[str] = Field(default_factory=list)
    turn_count: int = 0
    max_turns: int = 30


class PauseRequest(BaseModel):
    reason: str = "student_requested"


class PauseResponse(BaseModel):
    session_id: str
    session_status: SessionLifecycle
    safety_state: SafetyState
    support_message: str
    audio: AudioPayload


class EndSessionRequest(BaseModel):
    skip_feedback: bool = False


class EndSessionResponse(BaseModel):
    session_id: str
    session_status: SessionLifecycle
    safety_state: SafetyState
    feedback: SessionFeedback | None = None
    message: str = ""


class DiagnosticsResponse(BaseModel):
    """Developer diagnostics ONLY — explicitly labelled nonclinical."""

    disclaimer: str = (
        "Nonclinical fictional simulation diagnostics for development and testing only. "
        "Do not interpret numerical values as clinical measures or learner diagnoses."
    )
    session_id: str
    session_status: SessionLifecycle
    safety_state: SafetyState
    consent_status: ConsentStatus
    simulated_state: BehaviouralState
    working_memory: WorkingMemory
    providers: dict[str, dict[str, object]]
    usage: dict[str, Any]
    events: list[dict[str, Any]]
