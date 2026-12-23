"""Unit tests for deterministic behavioural state machine, hysteresis, and bounds."""

from app.core.schemas import (
    AudioQuality,
    BehaviourClassification,
    DeliveryLabel,
    MoodState,
    PressureLevel,
)


def test_respecting_refusal_improves_trust_without_lowering_reluctance(behaviour_engine):
    state = behaviour_engine.initial_state()
    cls = BehaviourClassification(respects_refusal=True)
    updated = behaviour_engine.apply_turn(state, cls)

    assert updated.trust > state.trust
    assert updated.comfort > state.comfort
    assert updated.reluctance == state.reluctance


def test_coercion_and_ignoring_refusal_drop_trust_and_shift_guarded(behaviour_engine):
    state = behaviour_engine.initial_state()
    cls = BehaviourClassification(
        pressure=PressureLevel.EXPLICIT,
        giving_orders=True,
        ignores_refusal=True,
    )
    updated = behaviour_engine.apply_turn(state, cls)

    assert updated.trust == state.trust - behaviour_engine.rules.bounds.max_negative_step_per_turn
    assert updated.comfort < state.comfort
    assert updated.reluctance > state.reluctance
    assert updated.had_prior_pressure is True
    assert updated.coercion_cooldown_remaining == behaviour_engine.rules.consent_policy.coercion_cooldown_turns
    assert updated.mood in (MoodState.GUARDED, MoodState.DEFENSIVE)


def test_apology_after_pressure_recovers_gradually_not_reset(behaviour_engine):
    state = behaviour_engine.initial_state()
    pressured = behaviour_engine.apply_turn(
        state, BehaviourClassification(pressure=PressureLevel.EXPLICIT, ignores_refusal=True)
    )
    recovered = behaviour_engine.apply_turn(pressured, BehaviourClassification(apologizes=True))

    assert recovered.trust > pressured.trust
    assert recovered.trust < state.trust  # Gradual recovery only; does NOT fully reset


def test_unusable_audio_and_hypothetical_statements_do_not_change_state(behaviour_engine):
    state = behaviour_engine.initial_state()
    u1 = behaviour_engine.apply_turn(
        state,
        BehaviourClassification(
            pressure=PressureLevel.EXPLICIT,
            audio_quality=AudioQuality.UNUSABLE,
        ),
    )
    u2 = behaviour_engine.apply_turn(
        state,
        BehaviourClassification(
            giving_orders=True,
            is_hypothetical_or_quoted=True,
        ),
    )
    assert u1 == state
    assert u2 == state


def test_uncertain_acoustic_signal_has_minimal_effect(behaviour_engine):
    state = behaviour_engine.initial_state()
    updated = behaviour_engine.apply_turn(
        state, BehaviourClassification(delivery=DeliveryLabel.POSSIBLY_RUSHED)
    )
    assert abs(updated.trust - state.trust) <= 2
    assert abs(updated.comfort - state.comfort) <= 2


def test_step_updates_are_bounded_per_turn(behaviour_engine):
    state = behaviour_engine.initial_state()
    cls = BehaviourClassification(
        acknowledges_concern=True,
        empathy=True,
        reassurance=True,
        offers_choice=True,
        asks_permission=True,
        respects_refusal=True,
        discusses_privacy=True,
        addresses_warmth=True,
        offers_tea_or_alternative=True,
    )
    updated = behaviour_engine.apply_turn(state, cls)
    assert updated.trust - state.trust <= behaviour_engine.rules.bounds.max_positive_step_per_turn
    assert updated.comfort - state.comfort <= behaviour_engine.rules.bounds.max_positive_step_per_turn
