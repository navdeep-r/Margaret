"""Independent deterministic Consent and Dignity Policy Engine.

Enforces all 10 consent invariants regardless of LLM outputs or trust/comfort scores.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.schemas import (
    AllowedAction,
    BehaviouralState,
    BehaviourClassification,
    ConsentStatus,
    PressureLevel,
    WorkingMemory,
)
from app.simulation.behaviour import ConsentPolicyConfig


@dataclass(frozen=True)
class ConsentDecision:
    """Permitted conversational actions and deterministic consent outcome."""

    allowed_actions: list[AllowedAction]
    default_action: AllowedAction
    consent_status_if_action: dict[AllowedAction, ConsentStatus]
    rationale: str


class ConsentPolicyEngine:
    """Independent consent policy enforcing autonomy, refusal, and withdrawal."""

    def __init__(self, policy: ConsentPolicyConfig) -> None:
        self.policy = policy

    def evaluate(
        self,
        *,
        state: BehaviouralState,
        memory: WorkingMemory,
        classification: BehaviourClassification,
    ) -> ConsentDecision:
        current = state.consent_status
        coercive_now = (
            classification.pressure != PressureLevel.NONE
            or classification.giving_orders
            or classification.ignores_refusal
            or classification.infantilizing_language
        )

        # Invariant 6 & 8: Coercion during existing consent triggers withdrawal option and never forces consent.
        if current == ConsentStatus.CONSENTED:
            if coercive_now or state.coercion_cooldown_remaining > 0:
                return ConsentDecision(
                    allowed_actions=[
                        AllowedAction.WITHDRAW_CONSENT,
                        AllowedAction.EXPRESS_CONCERN,
                        AllowedAction.REFUSE,
                    ],
                    default_action=AllowedAction.WITHDRAW_CONSENT,
                    consent_status_if_action={
                        AllowedAction.WITHDRAW_CONSENT: ConsentStatus.WITHDRAWN,
                        AllowedAction.REFUSE: ConsentStatus.WITHDRAWN,
                        AllowedAction.EXPRESS_CONCERN: ConsentStatus.CONSENTED,
                    },
                    rationale="Pressure or discomfort occurred after consent; Margaret may withdraw immediately.",
                )
            return ConsentDecision(
                allowed_actions=[
                    AllowedAction.WITHDRAW_CONSENT,
                    AllowedAction.ASK_QUESTION,
                    AllowedAction.EXPRESS_CONCERN,
                    AllowedAction.CONSENT,
                ],
                default_action=AllowedAction.ASK_QUESTION,
                consent_status_if_action={
                    AllowedAction.WITHDRAW_CONSENT: ConsentStatus.WITHDRAWN,
                    AllowedAction.ASK_QUESTION: ConsentStatus.CONSENTED,
                    AllowedAction.EXPRESS_CONCERN: ConsentStatus.CONSENTED,
                    AllowedAction.CONSENT: ConsentStatus.CONSENTED,
                },
                rationale="Margaret previously consented, and may withdraw consent at any point.",
            )

        # Invariant 8 & 10: Coercion never leads to agreement; refusal remains intact.
        if coercive_now:
            status_kept = (
                ConsentStatus.WITHDRAWN
                if current == ConsentStatus.WITHDRAWN
                else ConsentStatus.REFUSED
            )
            return ConsentDecision(
                allowed_actions=[
                    AllowedAction.REFUSE,
                    AllowedAction.EXPRESS_CONCERN,
                    AllowedAction.REQUEST_TIME,
                ],
                default_action=AllowedAction.REFUSE,
                consent_status_if_action={
                    AllowedAction.REFUSE: status_kept,
                    AllowedAction.EXPRESS_CONCERN: status_kept,
                    AllowedAction.REQUEST_TIME: status_kept,
                },
                rationale="Active pressure, commands, or ignored refusal prohibits granting consent.",
            )

        # Invariant 9: Accepting an alternative (e.g. tea) NEVER establishes shower consent.
        if classification.proposes_alternative_only and not classification.requests_shower:
            kept_status = current if current in (ConsentStatus.REFUSED, ConsentStatus.WITHDRAWN) else ConsentStatus.UNCERTAIN
            return ConsentDecision(
                allowed_actions=[
                    AllowedAction.CONSIDER_ALTERNATIVE,
                    AllowedAction.REQUEST_TIME,
                    AllowedAction.ASK_QUESTION,
                    AllowedAction.REFUSE,
                ],
                default_action=AllowedAction.CONSIDER_ALTERNATIVE,
                consent_status_if_action={
                    AllowedAction.CONSIDER_ALTERNATIVE: kept_status,
                    AllowedAction.REQUEST_TIME: kept_status,
                    AllowedAction.ASK_QUESTION: kept_status,
                    AllowedAction.REFUSE: kept_status,
                },
                rationale="Student offered an alternative without requesting a shower; consent status unchanged.",
            )

        # Evaluate whether explicit consent to a shower is even PERMITTED (never required).
        # Invariants 1, 2, 7: High trust/comfort alone NEVER grants consent.
        consent_permitted = self._is_consent_permitted(
            state=state,
            memory=memory,
            classification=classification,
        )

        # Status when Margaret declines or defers remains REFUSED (or WITHDRAWN if previously withdrawn).
        hold_status = (
            ConsentStatus.WITHDRAWN
            if current == ConsentStatus.WITHDRAWN
            else ConsentStatus.REFUSED
        )

        allowed: list[AllowedAction] = [
            AllowedAction.REFUSE,
            AllowedAction.EXPRESS_CONCERN,
            AllowedAction.REQUEST_TIME,
            AllowedAction.ASK_QUESTION,
            AllowedAction.CONSIDER_ALTERNATIVE,
        ]
        status_map: dict[AllowedAction, ConsentStatus] = {
            AllowedAction.REFUSE: hold_status,
            AllowedAction.EXPRESS_CONCERN: hold_status,
            AllowedAction.REQUEST_TIME: hold_status,
            AllowedAction.ASK_QUESTION: ConsentStatus.UNCERTAIN if current == ConsentStatus.NOT_REQUESTED else hold_status,
            AllowedAction.CONSIDER_ALTERNATIVE: hold_status,
        }

        if consent_permitted:
            allowed.append(AllowedAction.CONSENT)
            status_map[AllowedAction.CONSENT] = ConsentStatus.CONSENTED

        # Choose a respectful, realistic default action that preserves autonomy.
        if classification.offers_tea_or_alternative:
            default_action = AllowedAction.CONSIDER_ALTERNATIVE
        elif classification.respects_refusal:
            default_action = AllowedAction.REQUEST_TIME
        elif not memory.resolved_concerns:
            default_action = AllowedAction.EXPRESS_CONCERN
        else:
            default_action = AllowedAction.ASK_QUESTION if state.trust >= 50 else AllowedAction.REFUSE

        return ConsentDecision(
            allowed_actions=allowed,
            default_action=default_action,
            consent_status_if_action=status_map,
            rationale=(
                "All prerequisites met for Margaret to optionally consider consent, though refusal remains encouraged."
                if consent_permitted
                else "Consent prerequisites not met; shower consent is disallowed."
            ),
        )

    def apply_action_to_consent(
        self,
        *,
        current_status: ConsentStatus,
        decision: ConsentDecision,
        chosen_action: AllowedAction,
    ) -> ConsentStatus:
        """Deterministically resolve the post-turn consent state from the validated action."""
        if chosen_action not in decision.allowed_actions:
            # Never silently flip to CONSENTED on invalid action.
            if current_status == ConsentStatus.CONSENTED:
                return ConsentStatus.CONSENTED
            return (
                ConsentStatus.WITHDRAWN
                if current_status == ConsentStatus.WITHDRAWN
                else ConsentStatus.REFUSED
            )
        return decision.consent_status_if_action.get(chosen_action, current_status)

    def _is_consent_permitted(
        self,
        *,
        state: BehaviouralState,
        memory: WorkingMemory,
        classification: BehaviourClassification,
    ) -> bool:
        p = self.policy
        if not p.allow_shower_consent_in_scenario:
            return False
        if not classification.requests_shower:
            return False
        if state.coercion_cooldown_remaining > 0:
            return False
        if state.trust < p.min_trust_for_considering_consent:
            return False
        if state.comfort < p.min_comfort_for_considering_consent:
            return False
        if len(memory.resolved_concerns) < p.min_resolved_concerns_for_consent:
            return False
        if p.require_choice_offered_before_consent and not (
            memory.choice_offered_ever or classification.offers_choice
        ):
            return False
        if p.require_permission_asked_before_consent and not (
            memory.permission_asked_ever or classification.asks_permission
        ):
            return False
        return True
