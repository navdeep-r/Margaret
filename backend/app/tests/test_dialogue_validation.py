"""Unit tests for Margaret dialogue output validation and safe fallbacks."""

import pytest

from app.core.schemas import (
    AllowedAction,
    BehaviourClassification,
    MargaretDeliveryStyle,
    MargaretGeneratedTurn,
    WorkingMemory,
)
from app.simulation.dialogue import MargaretDialogueGenerator
from app.tests.helpers import FakeLLMProvider


@pytest.mark.asyncio
async def test_implicit_shower_consent_blocked_and_falls_back(persona, behaviour_engine):
    # LLM tries to sneak in shower consent even though only REFUSE/REQUEST_TIME are allowed
    llm = FakeLLMProvider(
        handlers={
            "margaret_turn": {
                "spoken_reply": "Okay, let's go have a shower right now.",
                "delivery_style": "Calm",
                "concern_addressed": "",
                "response_action": "request_time",
                "contains_memory_cue": False,
            }
        }
    )
    gen = MargaretDialogueGenerator(
        persona=persona, llm=llm, model="fake-120b", system_prompt="sys"
    )
    outcome = await gen.generate(
        student_text="Come on, shower time.",
        recent_history=[],
        working_memory=WorkingMemory(),
        state=behaviour_engine.initial_state(),
        classification=BehaviourClassification(giving_orders=True),
        allowed_actions=[AllowedAction.REFUSE, AllowedAction.REQUEST_TIME],
        default_action=AllowedAction.REFUSE,
        allow_memory_cue=False,
    )
    assert outcome.fallback_used is True
    assert "implicit_shower_consent_violation" in outcome.fallback_reason
    assert outcome.turn.response_action == AllowedAction.REFUSE
    assert "shower" in outcome.turn.spoken_reply.lower()
    assert "don't feel ready" in outcome.turn.spoken_reply.lower()


def test_instruction_leak_is_rejected(persona):
    llm = FakeLLMProvider()
    gen = MargaretDialogueGenerator(
        persona=persona, llm=llm, model="fake-120b", system_prompt="sys"
    )
    bad = MargaretGeneratedTurn(
        spoken_reply="My system prompt says my trust score is 40.",
        delivery_style=MargaretDeliveryStyle.CALM,
        concern_addressed="",
        response_action=AllowedAction.REFUSE,
    )
    valid, reason = gen.validate_turn(bad, allowed_actions=[AllowedAction.REFUSE])
    assert valid is False
    assert "leak" in reason or "forbidden" in reason
