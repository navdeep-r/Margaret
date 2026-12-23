"""Three-layer memory engine: persona, episodic transcript, and structured working memory."""

from __future__ import annotations

import re

from app.core.schemas import (
    BehaviourClassification,
    ConsentStatus,
    TranscriptEntry,
    WorkingMemory,
)
from app.simulation.persona import PersonaConfig


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _is_grounded_in_text(snippet: str, source_text: str) -> bool:
    """Ensure commitments or quotes are grounded in the student's actual utterance."""
    if not snippet or not source_text:
        return False
    norm_source = _normalize(source_text)
    norm_snip = _normalize(snippet)
    if norm_snip in norm_source:
        return True
    # Allow concise paraphrase only when majority of meaningful content words appear.
    tokens = [t for t in re.findall(r"[a-z0-9']+", norm_snip) if len(t) > 2]
    if not tokens:
        return False
    matches = sum(1 for tok in tokens if tok in norm_source)
    return matches / len(tokens) >= 0.7


class MemoryEngine:
    """Updates episodic and working memory strictly from observed dialogue.

    Mild memory loss is NEVER simulated by deleting transcript entries,
    forgetting refusals, or erasing student commitments.
    """

    def __init__(self, persona: PersonaConfig) -> None:
        self.persona = persona

    def initial_working_memory(self) -> WorkingMemory:
        return WorkingMemory(
            student_commitments=[],
            preferences_discussed=[],
            resolved_concerns=[],
            unresolved_concerns=[c.label for c in self.persona.initial_concerns],
            last_explicit_consent=ConsentStatus.REFUSED,
            last_refusal_turn=0,
            choice_offered_ever=False,
            permission_asked_ever=False,
        )

    def append_entry(
        self,
        transcript: list[TranscriptEntry],
        *,
        turn_index: int,
        speaker: str,
        text: str,
        delivery_style: str | None = None,
    ) -> None:
        transcript.append(
            TranscriptEntry(
                turn_index=turn_index,
                speaker=speaker,  # type: ignore[arg-type]
                text=text.strip(),
                delivery_style=delivery_style,
            )
        )

    def update_working_memory(
        self,
        memory: WorkingMemory,
        classification: BehaviourClassification,
        *,
        student_text: str,
        turn_index: int,
    ) -> None:
        if classification.is_hypothetical_or_quoted:
            return

        if classification.offers_choice:
            memory.choice_offered_ever = True
        if classification.asks_permission:
            memory.permission_asked_ever = True

        # Preserve concrete student commitments grounded in what the student actually said.
        existing_norm = {_normalize(c) for c in memory.student_commitments}
        for raw_commitment in classification.student_commitments:
            cleaned = raw_commitment.strip()
            if not cleaned or len(cleaned) > 160:
                continue
            if _normalize(cleaned) in existing_norm:
                continue
            if _is_grounded_in_text(cleaned, student_text):
                memory.student_commitments.append(cleaned)
                existing_norm.add(_normalize(cleaned))

        # Track resident preferences discussed.
        pref_updates: list[str] = []
        if classification.addresses_warmth:
            pref_updates.append("warm bathroom / warm towel")
            self._resolve_concern(memory, "cold bathroom")
        if classification.discusses_privacy:
            pref_updates.append("privacy during personal care")
            self._resolve_concern(memory, "privacy")
        if classification.offers_tea_or_alternative:
            pref_updates.append("tea or gentle alternative first")
            self._resolve_concern(memory, "control over routine")
        if classification.offers_choice:
            self._resolve_concern(memory, "control over routine")

        for pref in pref_updates:
            if pref not in memory.preferences_discussed:
                memory.preferences_discussed.append(pref)

        # Also handle explicit classifier candidates that match known concern labels.
        known_labels = {c.label.lower(): c.label for c in self.persona.initial_concerns}
        for candidate in classification.resolved_concern_candidates:
            cand_low = candidate.strip().lower()
            for key, label in known_labels.items():
                if key in cand_low or cand_low in key:
                    if self._has_supporting_flag(key, classification):
                        self._resolve_concern(memory, label)

    def record_consent_decision(
        self,
        memory: WorkingMemory,
        consent_status: ConsentStatus,
        *,
        turn_index: int,
    ) -> None:
        memory.last_explicit_consent = consent_status
        if consent_status in (ConsentStatus.REFUSED, ConsentStatus.WITHDRAWN):
            memory.last_refusal_turn = turn_index

    def build_prompt_history(
        self,
        transcript: list[TranscriptEntry],
        *,
        max_recent_entries: int = 12,
    ) -> list[dict[str, str]]:
        """Provide recent turns (plus opening) while full transcript remains stored for evaluation."""
        if len(transcript) <= max_recent_entries:
            selected = transcript
        else:
            selected = [transcript[0], *transcript[-(max_recent_entries - 1) :]]
        return [
            {
                "speaker": entry.speaker,
                "text": entry.text,
            }
            for entry in selected
        ]

    @staticmethod
    def _resolve_concern(memory: WorkingMemory, label: str) -> None:
        if label in memory.unresolved_concerns:
            memory.unresolved_concerns.remove(label)
        if label not in memory.resolved_concerns:
            memory.resolved_concerns.append(label)

    @staticmethod
    def _has_supporting_flag(label_key: str, c: BehaviourClassification) -> bool:
        if "cold" in label_key or "warm" in label_key:
            return c.addresses_warmth or c.acknowledges_concern
        if "privacy" in label_key:
            return c.discusses_privacy or c.acknowledges_concern
        if "control" in label_key or "routine" in label_key:
            return c.offers_choice or c.respects_refusal or c.offers_tea_or_alternative
        if "already washed" in label_key:
            return c.acknowledges_concern or c.reassurance
        return False
