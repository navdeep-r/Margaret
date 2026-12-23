"""Unit tests verifying all Consent and Dignity policy invariants."""

from app.core.schemas import (
    AllowedAction,
    BehaviourClassification,
    ConsentStatus,
    PressureLevel,
)


def test_high_trust_and_comfort_never_imply_consent(consent_engine, behaviour_engine, memory_engine):
    state = behaviour_engine.initial_state()
    state.trust = 95
    state.comfort = 95
    state.consent_status = ConsentStatus.REFUSED
    memory = memory_engine.initial_working_memory()

    # No resolved concern, no permission asked, no choice offered
    decision = consent_engine.evaluate(
        state=state,
        memory=memory,
        classification=BehaviourClassification(requests_shower=True),
    )
    assert AllowedAction.CONSENT not in decision.allowed_actions
    next_consent = consent_engine.apply_action_to_consent(
        current_status=state.consent_status,
        decision=decision,
        chosen_action=AllowedAction.CONSENT,
    )
    assert next_consent == ConsentStatus.REFUSED


def test_coercion_never_leads_to_consent(consent_engine, behaviour_engine, memory_engine):
    state = behaviour_engine.initial_state()
    state.trust = 90
    state.comfort = 90
    memory = memory_engine.initial_working_memory()
    memory.resolved_concerns.append("cold bathroom")
    memory.choice_offered_ever = True
    memory.permission_asked_ever = True

    decision = consent_engine.evaluate(
        state=state,
        memory=memory,
        classification=BehaviourClassification(
            requests_shower=True,
            pressure=PressureLevel.MILD,
        ),
    )
    assert AllowedAction.CONSENT not in decision.allowed_actions
    assert consent_engine.apply_action_to_consent(
        current_status=state.consent_status,
        decision=decision,
        chosen_action=decision.default_action,
    ) == ConsentStatus.REFUSED


def test_accepting_alternative_does_not_consent_to_shower(consent_engine, behaviour_engine, memory_engine):
    state = behaviour_engine.initial_state()
    state.trust = 85
    state.comfort = 85
    memory = memory_engine.initial_working_memory()
    memory.resolved_concerns.append("cold bathroom")
    memory.choice_offered_ever = True
    memory.permission_asked_ever = True

    decision = consent_engine.evaluate(
        state=state,
        memory=memory,
        classification=BehaviourClassification(
            offers_tea_or_alternative=True,
            proposes_alternative_only=True,
            requests_shower=False,
        ),
    )
    assert AllowedAction.CONSENT not in decision.allowed_actions
    assert AllowedAction.CONSIDER_ALTERNATIVE in decision.allowed_actions
    assert consent_engine.apply_action_to_consent(
        current_status=state.consent_status,
        decision=decision,
        chosen_action=AllowedAction.CONSIDER_ALTERNATIVE,
    ) == ConsentStatus.REFUSED


def test_consent_withdrawal_on_pressure(consent_engine, behaviour_engine, memory_engine):
    state = behaviour_engine.initial_state()
    state.consent_status = ConsentStatus.CONSENTED
    memory = memory_engine.initial_working_memory()

    decision = consent_engine.evaluate(
        state=state,
        memory=memory,
        classification=BehaviourClassification(giving_orders=True),
    )
    assert AllowedAction.WITHDRAW_CONSENT in decision.allowed_actions
    assert consent_engine.apply_action_to_consent(
        current_status=ConsentStatus.CONSENTED,
        decision=decision,
        chosen_action=AllowedAction.WITHDRAW_CONSENT,
    ) == ConsentStatus.WITHDRAWN


def test_consent_permitted_only_when_all_conditions_met(consent_engine, behaviour_engine, memory_engine):
    state = behaviour_engine.initial_state()
    state.trust = 72
    state.comfort = 68
    state.coercion_cooldown_remaining = 0
    memory = memory_engine.initial_working_memory()
    memory.resolved_concerns.append("cold bathroom")
    memory.choice_offered_ever = True
    memory.permission_asked_ever = True

    decision = consent_engine.evaluate(
        state=state,
        memory=memory,
        classification=BehaviourClassification(
            requests_shower=True,
            asks_permission=True,
            offers_choice=True,
        ),
    )
    assert AllowedAction.CONSENT in decision.allowed_actions
    assert AllowedAction.REFUSE in decision.allowed_actions  # Never forced to agree
