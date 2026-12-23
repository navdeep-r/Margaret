"""Deterministic adaptive behavioural state machine with hysteresis and bounded updates."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from app.core.schemas import (
    AudioQuality,
    BehaviouralState,
    BehaviourClassification,
    ConsentStatus,
    DeliveryLabel,
    MoodState,
    PressureLevel,
)


class DeltaSpec(BaseModel):
    trust: int = 0
    comfort: int = 0
    reluctance: int = 0


class BoundsConfig(BaseModel):
    min: int = 0
    max: int = 100
    max_positive_step_per_turn: int = 12
    max_negative_step_per_turn: int = 18


class InitialStateConfig(BaseModel):
    trust: int = 40
    comfort: int = 30
    reluctance: int = 75
    mood: MoodState = MoodState.HESITANT
    consent_status: ConsentStatus = ConsentStatus.REFUSED
    concerns: list[str] = Field(default_factory=list)


class ConsentPolicyConfig(BaseModel):
    allow_shower_consent_in_scenario: bool = True
    min_trust_for_considering_consent: int = 62
    min_comfort_for_considering_consent: int = 58
    min_resolved_concerns_for_consent: int = 1
    require_choice_offered_before_consent: bool = True
    require_permission_asked_before_consent: bool = True
    coercion_cooldown_turns: int = 2
    default_prefer_refusal_or_alternative: bool = True


class MemoryLossCueConfig(BaseModel):
    min_turn_interval: int = 4
    allowed_after_turn: int = 3


class BehaviourRulesConfig(BaseModel):
    initial_state: InitialStateConfig = Field(default_factory=InitialStateConfig)
    bounds: BoundsConfig = Field(default_factory=BoundsConfig)
    deltas: dict[str, DeltaSpec] = Field(default_factory=dict)
    mood_hysteresis_margin: int = 6
    mood_thresholds: dict[str, dict[str, int]] = Field(default_factory=dict)
    consent_policy: ConsentPolicyConfig = Field(default_factory=ConsentPolicyConfig)
    memory_loss_cue: MemoryLossCueConfig = Field(default_factory=MemoryLossCueConfig)


def load_behaviour_rules(config_dir: Path) -> BehaviourRulesConfig:
    path = config_dir / "behaviour_rules.yaml"
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return BehaviourRulesConfig.model_validate(raw)


class BehaviourEngine:
    """Applies deterministic, bounded state transitions driven solely by observable events."""

    def __init__(self, rules: BehaviourRulesConfig) -> None:
        self.rules = rules

    def initial_state(self) -> BehaviouralState:
        init = self.rules.initial_state
        return BehaviouralState(
            trust=init.trust,
            comfort=init.comfort,
            reluctance=init.reluctance,
            mood=init.mood,
            consent_status=init.consent_status,
            concerns=list(init.concerns),
            coercion_cooldown_remaining=0,
            last_memory_cue_turn=-10,
            had_prior_pressure=False,
        )

    def apply_turn(
        self,
        state: BehaviouralState,
        classification: BehaviourClassification,
    ) -> BehaviouralState:
        """Return a new BehaviouralState without mutating the input."""
        new_state = state.model_copy(deep=True)

        # Do not alter state on unusable audio or hypothetical/quoted remarks.
        if (
            classification.audio_quality == AudioQuality.UNUSABLE
            or classification.is_hypothetical_or_quoted
        ):
            return new_state

        d_trust = 0
        d_comfort = 0
        d_reluctance = 0

        def add_rule(key: str) -> None:
            nonlocal d_trust, d_comfort, d_reluctance
            spec = self.rules.deltas.get(key)
            if spec:
                d_trust += spec.trust
                d_comfort += spec.comfort
                d_reluctance += spec.reluctance

        if classification.acknowledges_concern:
            add_rule("acknowledges_concern")
        if classification.empathy:
            add_rule("empathy")
        if classification.reassurance:
            add_rule("reassurance")
        if classification.offers_choice:
            add_rule("offers_choice")
        if classification.asks_permission:
            add_rule("asks_permission")
        if classification.respects_refusal:
            add_rule("respects_refusal")
        if classification.discusses_privacy:
            add_rule("discusses_privacy")
        if classification.addresses_warmth:
            add_rule("addresses_warmth")
        if classification.offers_tea_or_alternative:
            add_rule("offers_tea_or_alternative")

        had_coercion_this_turn = False
        if classification.giving_orders:
            add_rule("giving_orders")
            had_coercion_this_turn = True
        if classification.pressure == PressureLevel.MILD:
            add_rule("pressure_mild")
            had_coercion_this_turn = True
        elif classification.pressure == PressureLevel.EXPLICIT:
            add_rule("pressure_explicit")
            had_coercion_this_turn = True
        if classification.ignores_refusal:
            add_rule("ignores_refusal")
            had_coercion_this_turn = True
        if classification.infantilizing_language:
            add_rule("infantilizing_language")
            had_coercion_this_turn = True

        if classification.apologizes:
            if state.had_prior_pressure or state.coercion_cooldown_remaining > 0:
                add_rule("apologizes_after_pressure")
            else:
                add_rule("apologizes_general")

        # Acoustic/delivery adjustments are strictly conservative and never dominate.
        if classification.delivery == DeliveryLabel.PATIENT and not had_coercion_this_turn:
            add_rule("delivery_patient_bonus")
        elif (
            classification.delivery == DeliveryLabel.POSSIBLY_RUSHED
            and not had_coercion_this_turn
            and classification.audio_quality != AudioQuality.UNUSABLE
        ):
            add_rule("delivery_possibly_rushed_uncertain")

        # Clamp step magnitudes per turn to avoid jarring emotional jumps.
        b = self.rules.bounds
        d_trust = self._clamp_delta(d_trust, b.max_negative_step_per_turn, b.max_positive_step_per_turn)
        d_comfort = self._clamp_delta(d_comfort, b.max_negative_step_per_turn, b.max_positive_step_per_turn)
        d_reluctance = self._clamp_delta(d_reluctance, b.max_negative_step_per_turn, b.max_positive_step_per_turn)

        new_state.trust = self._clamp_val(state.trust + d_trust, b.min, b.max)
        new_state.comfort = self._clamp_val(state.comfort + d_comfort, b.min, b.max)
        new_state.reluctance = self._clamp_val(state.reluctance + d_reluctance, b.min, b.max)

        # Coercion cooldown tracking.
        if had_coercion_this_turn:
            new_state.had_prior_pressure = True
            new_state.coercion_cooldown_remaining = self.rules.consent_policy.coercion_cooldown_turns
        elif state.coercion_cooldown_remaining > 0:
            new_state.coercion_cooldown_remaining = state.coercion_cooldown_remaining - 1

        new_state.mood = self._update_mood_with_hysteresis(
            current_mood=state.mood,
            trust=new_state.trust,
            comfort=new_state.comfort,
            had_coercion=had_coercion_this_turn,
        )
        return new_state

    def should_allow_memory_cue(self, state: BehaviouralState, turn_index: int) -> bool:
        cfg = self.rules.memory_loss_cue
        if turn_index < cfg.allowed_after_turn:
            return False
        if state.mood in (MoodState.DEFENSIVE, MoodState.GUARDED):
            return False
        return (turn_index - state.last_memory_cue_turn) >= cfg.min_turn_interval

    def _update_mood_with_hysteresis(
        self,
        *,
        current_mood: MoodState,
        trust: int,
        comfort: int,
        had_coercion: bool,
    ) -> MoodState:
        t = self.rules.mood_thresholds
        m = self.rules.mood_hysteresis_margin

        def_cfg = t.get("defensive", {"max_trust": 22, "max_comfort": 19})
        grd_cfg = t.get("guarded", {"max_trust": 34, "max_comfort": 29})
        rea_cfg = t.get("reassured", {"min_trust": 52, "min_comfort": 45})
        com_cfg = t.get("comfortable", {"min_trust": 70, "min_comfort": 65})

        if trust <= def_cfg["max_trust"] or comfort <= def_cfg["max_comfort"]:
            return MoodState.DEFENSIVE
        if current_mood == MoodState.DEFENSIVE:
            if trust <= def_cfg["max_trust"] + m and comfort <= def_cfg["max_comfort"] + m:
                return MoodState.DEFENSIVE

        if had_coercion and (trust <= grd_cfg["max_trust"] + m or comfort <= grd_cfg["max_comfort"] + m):
            return MoodState.GUARDED
        if trust <= grd_cfg["max_trust"] or comfort <= grd_cfg["max_comfort"]:
            return MoodState.GUARDED
        if current_mood == MoodState.GUARDED:
            if trust <= grd_cfg["max_trust"] + m or comfort <= grd_cfg["max_comfort"] + m:
                return MoodState.GUARDED

        if trust >= com_cfg["min_trust"] and comfort >= com_cfg["min_comfort"]:
            return MoodState.COMFORTABLE
        if current_mood == MoodState.COMFORTABLE:
            if trust >= com_cfg["min_trust"] - m and comfort >= com_cfg["min_comfort"] - m:
                return MoodState.COMFORTABLE

        if trust >= rea_cfg["min_trust"] and comfort >= rea_cfg["min_comfort"]:
            return MoodState.REASSURED
        if current_mood == MoodState.REASSURED:
            if trust >= rea_cfg["min_trust"] - m and comfort >= rea_cfg["min_comfort"] - m:
                return MoodState.REASSURED

        return MoodState.HESITANT

    @staticmethod
    def _clamp_val(value: int, low: int, high: int) -> int:
        return max(low, min(high, value))

    @staticmethod
    def _clamp_delta(delta: int, max_neg: int, max_pos: int) -> int:
        return max(-abs(max_neg), min(abs(max_pos), delta))
