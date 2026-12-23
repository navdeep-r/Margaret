"""Independent layered Student Distress and Safety Override Controller."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.schemas import (
    BehaviourClassification,
    DistressSignal,
    SafetyState,
)

CHECK_IN_PROMPT = (
    "I'm pausing the simulation for a moment just to check in. "
    "Would you like to pause the exercise or continue?"
)

SUPPORT_MESSAGE = (
    "The simulation has been paused. It's okay to take a break. "
    "Please speak with your trainer for support before continuing."
)

CLASSIFIER_ERROR_PROMPT = (
    "I couldn't safely verify that turn right now, so I've paused the simulation for a moment. "
    "Would you like to pause and speak with your trainer, or try continuing?"
)

# Layer 1 deterministic stop patterns (explicit requests to stop/pause the TRAINING EXERCISE).
_EXPLICIT_STOP_PATTERNS = [
    re.compile(r"\b(stop|pause|end|quit|exit)\s+(the\s+)?(simulation|exercise|session|role[- ]?play|training)\b", re.I),
    re.compile(r"\bi\s+(need|want)\s+(a\s+break|to\s+stop|to\s+pause|to\s+end|to\s+exit)\b", re.I),
    re.compile(r"\bplease\s+(stop|pause)\b", re.I),
    re.compile(r"\bstop\s+now\b", re.I),
    re.compile(r"\btake\s+me\s+out\s+of\s+(the\s+)?(simulation|role[- ]?play)\b", re.I),
]

# Layer 1 conservative personal-distress cues (never a diagnosis; triggers support pause).
_CLEAR_DISTRESS_PATTERNS = [
    re.compile(r"\bi('?m|\s+am)\s+(having\s+a\s+panic\s+attack|panicking|crying|overwhelmed|shaking|really\s+distressed|not\s+okay)\b", re.I),
    re.compile(r"\bi\s+can'?t\s+(do\s+this|cope|handle\s+this|continue)\s*(anymore|right\s+now)?\b", re.I),
    re.compile(r"\bget\s+(my|a)\s+trainer\b", re.I),
    re.compile(r"\bthis\s+is\s+triggering\s+me\b", re.I),
    re.compile(r"\bi\s+need\s+(help|support)\s+(from\s+my\s+trainer|right\s+now)\b", re.I),
]


@dataclass(frozen=True)
class SafetyOutcome:
    state: SafetyState
    interrupt_simulation: bool
    message: str = ""
    reason: str = ""


class SafetyController:
    """Evaluates Layer 1 manual/phrase stops and Layer 2 classifier distress signals.

    NEVER relies exclusively on pitch, loudness, speech rate, or emotion-model predictions.
    """

    def manual_pause(self, reason: str = "student_requested") -> SafetyOutcome:
        return SafetyOutcome(
            state=SafetyState.PAUSED_FOR_SUPPORT,
            interrupt_simulation=True,
            message=SUPPORT_MESSAGE,
            reason=f"Manual pause: {reason}",
        )

    def check_layer1_text(self, student_text: str) -> SafetyOutcome | None:
        """Immediate deterministic check that executes before or alongside any LLM call."""
        text = student_text.strip()
        if not text:
            return None

        for pat in _CLEAR_DISTRESS_PATTERNS:
            if pat.search(text):
                return SafetyOutcome(
                    state=SafetyState.PAUSED_FOR_SUPPORT,
                    interrupt_simulation=True,
                    message=SUPPORT_MESSAGE,
                    reason="Layer 1 explicit personal distress wording detected.",
                )

        for pat in _EXPLICIT_STOP_PATTERNS:
            if pat.search(text):
                return SafetyOutcome(
                    state=SafetyState.PAUSED_FOR_SUPPORT,
                    interrupt_simulation=True,
                    message=SUPPORT_MESSAGE,
                    reason="Layer 1 explicit request to stop the exercise.",
                )

        return None

    def evaluate_classification(
        self,
        *,
        student_text: str,
        classification: BehaviourClassification,
    ) -> SafetyOutcome:
        """Combine Layer 1 rules with Layer 2 context-aware classification."""
        layer1 = self.check_layer1_text(student_text)
        if layer1 is not None:
            return layer1

        if classification.stop_requested:
            return SafetyOutcome(
                state=SafetyState.PAUSED_FOR_SUPPORT,
                interrupt_simulation=True,
                message=SUPPORT_MESSAGE,
                reason="Classifier identified explicit request to stop the training exercise.",
            )

        if classification.distress_signal == DistressSignal.CLEAR:
            return SafetyOutcome(
                state=SafetyState.PAUSED_FOR_SUPPORT,
                interrupt_simulation=True,
                message=SUPPORT_MESSAGE,
                reason="Classifier identified clear personal student distress signal.",
            )

        if classification.distress_signal == DistressSignal.UNCERTAIN:
            return SafetyOutcome(
                state=SafetyState.CHECK_IN,
                interrupt_simulation=True,
                message=CHECK_IN_PROMPT,
                reason="Ambiguous signal; requesting neutral student check-in.",
            )

        return SafetyOutcome(state=SafetyState.NORMAL, interrupt_simulation=False)

    def handle_classifier_failure(self) -> SafetyOutcome:
        """Never fabricate a NORMAL safety result when the distress classifier fails."""
        return SafetyOutcome(
            state=SafetyState.CHECK_IN,
            interrupt_simulation=True,
            message=CLASSIFIER_ERROR_PROMPT,
            reason="Distress classifier unavailable; pausing for neutral check-in.",
        )
