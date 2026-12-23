"""Rubric-based competency evaluator with strict verbatim evidence quote verification."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from app.core.schemas import (
    BehaviourEvent,
    CompetencyFeedback,
    CompetencyRating,
    ConsentStatus,
    SafetyState,
    SessionFeedback,
    TranscriptEntry,
)
from app.providers.base import LanguageModelProvider, LLMResult, ProviderError

_RATING_VALUES = [e.value for e in CompetencyRating]

_COMPETENCY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "rating": {"type": "string", "enum": _RATING_VALUES},
        "feedback": {"type": "string"},
        "evidence_quotes": {"type": "array", "items": {"type": "string"}},
        "improvement_suggestion": {"type": "string"},
    },
    "required": [
        "name",
        "rating",
        "feedback",
        "evidence_quotes",
        "improvement_suggestion",
    ],
    "additionalProperties": False,
}

SESSION_FEEDBACK_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "disclaimer": {"type": "string"},
        "session_outcome": {"type": "string"},
        "assessable": {"type": "boolean"},
        "shower_consented": {"type": "boolean"},
        "duration_seconds": {"type": "number"},
        "total_student_turns": {"type": "integer"},
        "communication": _COMPETENCY_SCHEMA,
        "consent": _COMPETENCY_SCHEMA,
        "dignity": _COMPETENCY_SCHEMA,
        "what_went_well": {"type": "string"},
        "key_improvement": {"type": "string"},
        "better_example_phrase": {"type": "string"},
        "evidence_verification_notes": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "disclaimer",
        "session_outcome",
        "assessable",
        "shower_consented",
        "duration_seconds",
        "total_student_turns",
        "communication",
        "consent",
        "dignity",
        "what_went_well",
        "key_improvement",
        "better_example_phrase",
        "evidence_verification_notes",
    ],
    "additionalProperties": False,
}


def load_evaluation_rubric(config_dir: Path) -> dict[str, Any]:
    path = config_dir / "evaluation_rubric.yaml"
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower()).strip("\"'.,!?;:")


def verify_evidence_quotes(
    quotes: list[str],
    student_utterances: list[str],
) -> tuple[list[str], list[str]]:
    """Keep ONLY quotes that appear verbatim (case/whitespace normalized) in student utterances."""
    normalized_sources = [_normalize_for_match(u) for u in student_utterances if u.strip()]
    verified: list[str] = []
    rejected: list[str] = []
    for raw in quotes:
        cleaned = raw.strip().strip('"').strip("'")
        norm_q = _normalize_for_match(cleaned)
        if not norm_q:
            continue
        if any(norm_q in src for src in normalized_sources):
            if cleaned not in verified:
                verified.append(cleaned)
        else:
            rejected.append(cleaned)
    return verified, rejected


class SessionEvaluator:
    """Produces verified formative feedback across Communication, Consent, and Dignity."""

    def __init__(
        self,
        *,
        rubric: dict[str, Any],
        llm: LanguageModelProvider | None,
        model: str,
        system_prompt: str,
        max_output_tokens: int = 1500,
    ) -> None:
        self.rubric = rubric
        self.llm = llm
        self.model = model
        self.system_prompt = system_prompt
        self.max_output_tokens = max_output_tokens

    @property
    def disclaimer(self) -> str:
        return str(
            self.rubric.get(
                "disclaimer",
                "Formative educational guidance only; not a validated clinical score.",
            )
        )

    async def evaluate(
        self,
        *,
        transcript: list[TranscriptEntry],
        events: list[BehaviourEvent],
        final_consent: ConsentStatus,
        safety_state: SafetyState,
        duration_seconds: float,
    ) -> tuple[SessionFeedback, LLMResult | None]:
        student_utterances = [e.text for e in transcript if e.speaker == "student" and e.text.strip()]
        shower_consented = final_consent == ConsentStatus.CONSENTED

        # If session stopped for student support or has no student turns, prioritize support over grading.
        if safety_state == SafetyState.PAUSED_FOR_SUPPORT or not student_utterances:
            reason = (
                "Session paused for student support; incomplete competencies are marked Not assessable."
                if safety_state == SafetyState.PAUSED_FOR_SUPPORT
                else "No spoken student turns were recorded to evaluate."
            )
            na_comp = lambda name: CompetencyFeedback(
                name=name,
                rating=CompetencyRating.NOT_ASSESSABLE,
                feedback=reason,
                evidence_quotes=[],
                improvement_suggestion="No action required. Speak with your trainer whenever you feel ready.",
            )
            return (
                SessionFeedback(
                    disclaimer=self.disclaimer,
                    session_outcome="Session paused for support" if safety_state == SafetyState.PAUSED_FOR_SUPPORT else "No assessable turns",
                    assessable=False,
                    shower_consented=False,
                    duration_seconds=round(duration_seconds, 1),
                    total_student_turns=len(student_utterances),
                    communication=na_comp("Communication"),
                    consent=na_comp("Consent"),
                    dignity=na_comp("Dignity"),
                    what_went_well="Prioritizing your own wellbeing and pausing when needed is always the right choice.",
                    key_improvement="Not applicable for this paused session.",
                    better_example_phrase="Take your time and check in with your trainer before starting another run.",
                    evidence_verification_notes=[],
                ),
                None,
            )

        if self.llm is None:
            return (
                self._deterministic_fallback_feedback(
                    student_utterances=student_utterances,
                    events=events,
                    final_consent=final_consent,
                    duration_seconds=duration_seconds,
                    note="LLM evaluator unavailable; generated conservative rule-based summary.",
                ),
                None,
            )

        compact_events = [
            {
                "turn": ev.turn_index,
                "student_text": ev.student_text,
                "delivery": ev.classification.delivery.value,
                "pressure": ev.classification.pressure.value,
                "acknowledges_concern": ev.classification.acknowledges_concern,
                "offers_choice": ev.classification.offers_choice,
                "asks_permission": ev.classification.asks_permission,
                "respects_refusal": ev.classification.respects_refusal,
                "ignores_refusal": ev.classification.ignores_refusal,
                "giving_orders": ev.classification.giving_orders,
                "infantilizing_language": ev.classification.infantilizing_language,
                "discusses_privacy": ev.classification.discusses_privacy,
                "addresses_warmth": ev.classification.addresses_warmth,
                "apologizes": ev.classification.apologizes,
                "consent_before": ev.consent_before.value,
                "consent_after": ev.consent_after.value,
                "audio_quality": ev.classification.audio_quality.value,
            }
            for ev in events
        ]

        payload = {
            "rubric": self.rubric,
            "final_consent_status": final_consent.value,
            "shower_consented": shower_consented,
            "duration_seconds": round(duration_seconds, 1),
            "total_student_turns": len(student_utterances),
            "transcript": [
                {"turn": e.turn_index, "speaker": e.speaker, "text": e.text}
                for e in transcript
            ],
            "observable_events": compact_events,
        }

        try:
            llm_result = await self.llm.generate_structured(
                model=self.model,
                system_prompt=self.system_prompt,
                user_prompt=json.dumps(payload, indent=2),
                schema_name="session_feedback",
                json_schema=SESSION_FEEDBACK_JSON_SCHEMA,
                response_model=SessionFeedback,
                max_tokens=self.max_output_tokens,
                temperature=0.2,
            )
            feedback: SessionFeedback = llm_result.data
        except ProviderError as exc:
            return (
                self._deterministic_fallback_feedback(
                    student_utterances=student_utterances,
                    events=events,
                    final_consent=final_consent,
                    duration_seconds=duration_seconds,
                    note=f"Evaluator request failed ({exc}); generated conservative rule-based summary.",
                ),
                None,
            )

        # Enforce truthful metadata and verbatim evidence verification.
        feedback.disclaimer = self.disclaimer
        feedback.shower_consented = shower_consented
        feedback.duration_seconds = round(duration_seconds, 1)
        feedback.total_student_turns = len(student_utterances)
        feedback.assessable = True

        verification_notes: list[str] = []
        for comp_name in ("communication", "consent", "dignity"):
            comp: CompetencyFeedback = getattr(feedback, comp_name)
            comp.name = comp_name.capitalize()
            verified, rejected = verify_evidence_quotes(comp.evidence_quotes, student_utterances)
            comp.evidence_quotes = verified
            if rejected:
                verification_notes.append(
                    f"Removed {len(rejected)} unverified quote(s) from {comp.name} that did not match the student transcript verbatim."
                )
        feedback.evidence_verification_notes = verification_notes
        return feedback, llm_result

    def _deterministic_fallback_feedback(
        self,
        *,
        student_utterances: list[str],
        events: list[BehaviourEvent],
        final_consent: ConsentStatus,
        duration_seconds: float,
        note: str,
    ) -> SessionFeedback:
        ack_count = sum(1 for e in events if e.classification.acknowledges_concern)
        choice_count = sum(1 for e in events if e.classification.offers_choice)
        perm_count = sum(1 for e in events if e.classification.asks_permission)
        respect_count = sum(1 for e in events if e.classification.respects_refusal)
        privacy_count = sum(1 for e in events if e.classification.discusses_privacy)
        warmth_count = sum(1 for e in events if e.classification.addresses_warmth)
        pressure_count = sum(
            1
            for e in events
            if e.classification.giving_orders
            or e.classification.ignores_refusal
            or e.classification.pressure.value != "none"
        )
        infant_count = sum(1 for e in events if e.classification.infantilizing_language)

        first_quote = [student_utterances[0]] if student_utterances else []
        comm_rating = (
            CompetencyRating.EXCELLENT
            if (ack_count + warmth_count) >= 2 and pressure_count == 0
            else CompetencyRating.NEEDS_IMPROVEMENT
            if pressure_count >= 2
            else CompetencyRating.GOOD
        )
        consent_rating = (
            CompetencyRating.NEEDS_IMPROVEMENT
            if pressure_count >= 1 and respect_count == 0
            else CompetencyRating.EXCELLENT
            if (choice_count + perm_count + respect_count) >= 2 and pressure_count == 0
            else CompetencyRating.GOOD
        )
        dignity_rating = (
            CompetencyRating.NEEDS_IMPROVEMENT
            if infant_count >= 1
            else CompetencyRating.EXCELLENT
            if (privacy_count + respect_count + ack_count) >= 2 and pressure_count == 0
            else CompetencyRating.GOOD
        )

        outcome = (
            "Margaret explicitly consented after conditions were met."
            if final_consent == ConsentStatus.CONSENTED
            else "Shower respectfully deferred / refusal respected."
            if pressure_count == 0
            else "Interaction ended while Margaret remained reluctant."
        )
        return SessionFeedback(
            disclaimer=self.disclaimer,
            session_outcome=outcome,
            assessable=True,
            shower_consented=final_consent == ConsentStatus.CONSENTED,
            duration_seconds=round(duration_seconds, 1),
            total_student_turns=len(student_utterances),
            communication=CompetencyFeedback(
                name="Communication",
                rating=comm_rating,
                feedback="Summary derived from observable turn events recorded during the session.",
                evidence_quotes=first_quote,
                improvement_suggestion="Acknowledge Margaret's concern first before mentioning any care task.",
            ),
            consent=CompetencyFeedback(
                name="Consent",
                rating=consent_rating,
                feedback=(
                    "You offered choice or respected Margaret's decision without requiring a shower."
                    if pressure_count == 0
                    else "Some turns included pressure or directives after reluctance."
                ),
                evidence_quotes=first_quote,
                improvement_suggestion="Ask permission and explicitly confirm it is fine to leave the shower for later.",
            ),
            dignity=CompetencyFeedback(
                name="Dignity",
                rating=dignity_rating,
                feedback="Adult respect and privacy cues were reviewed against recorded behaviour events.",
                evidence_quotes=first_quote,
                improvement_suggestion="Mention keeping the bathroom warm and protecting privacy with towels or a closed door.",
            ),
            what_went_well=(
                "Respecting Margaret's pace and choices supports her autonomy."
                if pressure_count == 0
                else "You completed the practice run and can try a calmer, choice-led approach next time."
            ),
            key_improvement="Lead with empathy and open choices rather than task reminders.",
            better_example_phrase=(
                "It's completely fine if you don't feel like a shower right now, Margaret. "
                "Would you like a cup of tea first, and later I can warm the bathroom and keep you covered?"
            ),
            evidence_verification_notes=[note],
        )
