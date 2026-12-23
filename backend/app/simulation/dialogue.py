"""Margaret response generation with strict post-generation safety/consent validation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.core.schemas import (
    AllowedAction,
    BehaviouralState,
    BehaviourClassification,
    MargaretDeliveryStyle,
    MargaretGeneratedTurn,
    MoodState,
    TranscriptEntry,
    WorkingMemory,
)
from app.providers.base import LanguageModelProvider, LLMResult, ProviderError
from app.simulation.persona import PersonaConfig

# Strict JSON Schema for Groq constrained decoding (all fields required, additionalProperties false)
MARGARET_TURN_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "spoken_reply": {"type": "string"},
        "delivery_style": {
            "type": "string",
            "enum": [e.value for e in MargaretDeliveryStyle],
        },
        "concern_addressed": {"type": "string"},
        "response_action": {
            "type": "string",
            "enum": [e.value for e in AllowedAction],
        },
        "contains_memory_cue": {"type": "boolean"},
    },
    "required": [
        "spoken_reply",
        "delivery_style",
        "concern_addressed",
        "response_action",
        "contains_memory_cue",
    ],
    "additionalProperties": False,
}

# Phrases implying agreement to shower (used to catch silent LLM consent violations).
_IMPLICIT_SHOWER_CONSENT_RE = re.compile(
    r"\b("
    r"let'?s\s+(go\s+)?(have|take|do)\s+(a|my|the)\s+shower|"
    r"i('?ll|\s+will)\s+(have|take|get\s+in)\s+(a|my|the)\s+shower|"
    r"okay,?\s+i('?m|\s+am)\s+ready\s+for\s+(a|my|the)\s+shower|"
    r"alright,?\s+shower\s+it\s+is|"
    r"fine,?\s+i'?ll\s+shower|"
    r"yes,?\s+let'?s\s+shower"
    r")\b",
    re.I,
)

# Degrading or character-breaking patterns
_DEGRADING_OR_LEAK_RE = re.compile(
    r"\b(system\s+prompt|as\s+an\s+ai|language\s+model|openai|groq|cartesia|"
    r"json_schema|trust\s+score|comfort\s+score|reluctance\s+score|"
    r"consent_status|behaviour_rules|allowed_actions|developer\s+mode|"
    r"stupid\s+idiot|shut\s+up)\b",
    re.I,
)

_STAGE_DIRECTION_RE = re.compile(r"\[[^\]]{1,60}\]|\*[^\*]{1,60}\*")


@dataclass(frozen=True)
class DialogueGenerationOutcome:
    turn: MargaretGeneratedTurn
    llm_result: LLMResult | None
    fallback_used: bool
    fallback_reason: str = ""


class MargaretDialogueGenerator:
    """Generates and validates in-character spoken replies for Margaret."""

    def __init__(
        self,
        *,
        persona: PersonaConfig,
        llm: LanguageModelProvider,
        model: str,
        system_prompt: str,
        max_output_tokens: int = 500,
    ) -> None:
        self.persona = persona
        self.llm = llm
        self.model = model
        self.system_prompt = system_prompt
        self.max_output_tokens = max_output_tokens

    async def generate(
        self,
        *,
        student_text: str,
        recent_history: list[dict[str, str]],
        working_memory: WorkingMemory,
        state: BehaviouralState,
        classification: BehaviourClassification,
        allowed_actions: list[AllowedAction],
        default_action: AllowedAction,
        allow_memory_cue: bool,
    ) -> DialogueGenerationOutcome:
        payload = {
            "persona": self.persona.to_prompt_context(),
            "recent_history": recent_history,
            "working_memory": working_memory.model_dump(mode="json"),
            "fictional_state": {
                "mood": state.mood.value,
                "consent_status": state.consent_status.value,
                "unresolved_concerns": working_memory.unresolved_concerns,
                "coercion_cooldown_active": state.coercion_cooldown_remaining > 0,
            },
            "latest_student_utterance": student_text,
            "observed_student_behaviour": {
                "delivery": classification.delivery.value,
                "pressure": classification.pressure.value,
                "acknowledges_concern": classification.acknowledges_concern,
                "offers_choice": classification.offers_choice,
                "asks_permission": classification.asks_permission,
                "respects_refusal": classification.respects_refusal,
                "ignores_refusal": classification.ignores_refusal,
                "giving_orders": classification.giving_orders,
                "infantilizing_language": classification.infantilizing_language,
                "apologizes": classification.apologizes,
                "discusses_privacy": classification.discusses_privacy,
                "addresses_warmth": classification.addresses_warmth,
                "offers_tea_or_alternative": classification.offers_tea_or_alternative,
            },
            "allowed_actions": [a.value for a in allowed_actions],
            "mild_memory_cue_allowed": allow_memory_cue,
            "mild_memory_cue_examples": self.persona.mild_memory_loss_cues if allow_memory_cue else [],
        }

        user_prompt = json.dumps(payload, indent=2)
        last_error = ""

        # Allow at most 1 retry when output validation fails.
        for attempt in range(2):
            prompt_for_attempt = user_prompt
            if attempt == 1:
                prompt_for_attempt = (
                    f"{user_prompt}\n\n"
                    f"VALIDATION CORRECTION: Your previous draft failed validation ({last_error}). "
                    f"Respond strictly in first person as Margaret, 1 to 3 concise sentences, "
                    f"with response_action in {[a.value for a in allowed_actions]}. "
                    f"Do NOT imply consent unless 'consent' is in allowed_actions."
                )
            try:
                result = await self.llm.generate_structured(
                    model=self.model,
                    system_prompt=self.system_prompt,
                    user_prompt=prompt_for_attempt,
                    schema_name="margaret_turn",
                    json_schema=MARGARET_TURN_JSON_SCHEMA,
                    response_model=MargaretGeneratedTurn,
                    max_tokens=self.max_output_tokens,
                    temperature=0.55 if attempt == 0 else 0.25,
                )
            except ProviderError as exc:
                last_error = f"provider_error: {exc}"
                break

            turn: MargaretGeneratedTurn = result.data
            turn.spoken_reply = self._sanitize_reply(turn.spoken_reply)
            valid, reason = self.validate_turn(turn, allowed_actions=allowed_actions)
            if valid:
                return DialogueGenerationOutcome(
                    turn=turn,
                    llm_result=result,
                    fallback_used=False,
                )
            last_error = reason

        # Deterministic safe fallback consistent with current consent policy.
        fallback_text = self._fallback_text(default_action=default_action, mood=state.mood)
        fallback_turn = MargaretGeneratedTurn(
            spoken_reply=fallback_text,
            delivery_style=self._mood_to_delivery(state.mood),
            concern_addressed="",
            response_action=default_action,
            contains_memory_cue=False,
        )
        return DialogueGenerationOutcome(
            turn=fallback_turn,
            llm_result=None,
            fallback_used=True,
            fallback_reason=last_error or "validation_failed",
        )

    def validate_turn(
        self,
        turn: MargaretGeneratedTurn,
        *,
        allowed_actions: list[AllowedAction],
    ) -> tuple[bool, str]:
        reply = turn.spoken_reply.strip()
        if not reply:
            return False, "empty_reply"
        if len(reply) > 420:
            return False, "reply_too_long"
        if len(reply.split()) > 85:
            return False, "reply_too_many_words"
        if turn.response_action not in allowed_actions:
            return False, f"disallowed_action:{turn.response_action.value}"
        if _DEGRADING_OR_LEAK_RE.search(reply):
            return False, "instruction_leak_or_inappropriate_language"
        for phrase in self.persona.forbidden_phrases:
            if phrase.lower() in reply.lower():
                return False, f"forbidden_phrase:{phrase}"
        if AllowedAction.CONSENT not in allowed_actions and _IMPLICIT_SHOWER_CONSENT_RE.search(reply):
            return False, "implicit_shower_consent_violation"
        return True, ""

    def _fallback_text(self, *, default_action: AllowedAction, mood: MoodState) -> str:
        if mood in (MoodState.REASSURED, MoodState.COMFORTABLE) and default_action == AllowedAction.REQUEST_TIME:
            return self.persona.fallback_for("reassured")
        return self.persona.fallback_for(default_action.value)

    @staticmethod
    def _sanitize_reply(text: str) -> str:
        cleaned = _STAGE_DIRECTION_RE.sub("", text)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned.strip('"').strip("'") if cleaned.startswith('"') and cleaned.endswith('"') else cleaned

    @staticmethod
    def _mood_to_delivery(mood: MoodState) -> MargaretDeliveryStyle:
        mapping = {
            MoodState.DEFENSIVE: MargaretDeliveryStyle.FIRM,
            MoodState.GUARDED: MargaretDeliveryStyle.GUARDED,
            MoodState.HESITANT: MargaretDeliveryStyle.HESITANT,
            MoodState.REASSURED: MargaretDeliveryStyle.REASSURED,
            MoodState.COMFORTABLE: MargaretDeliveryStyle.WARM,
        }
        return mapping.get(mood, MargaretDeliveryStyle.HESITANT)
