"""Unit tests for evaluator rubric, evidence verification, and paused-session handling."""

import pytest

from app.core.schemas import (
    CompetencyRating,
    ConsentStatus,
    SafetyState,
    TranscriptEntry,
)
from app.simulation.evaluator import SessionEvaluator, verify_evidence_quotes
from app.tests.helpers import FakeLLMProvider


def test_evidence_quote_verification_strips_fabricated_quotes():
    utterances = [
        "Take your time Margaret, would you like a cup of tea first?",
        "That is completely fine if you do not want a shower today.",
    ]
    verified, rejected = verify_evidence_quotes(
        [
            "would you like a cup of tea first",
            "I forced you to get dressed immediately",
        ],
        utterances,
    )
    assert len(verified) == 1
    assert "cup of tea" in verified[0]
    assert len(rejected) == 1
    assert "forced" in rejected[0]


@pytest.mark.asyncio
async def test_paused_session_is_marked_not_assessable(rubric):
    evaluator = SessionEvaluator(
        rubric=rubric, llm=None, model="fake", system_prompt="eval"
    )
    feedback, _ = await evaluator.evaluate(
        transcript=[TranscriptEntry(turn_index=1, speaker="student", text="I need a break.")],
        events=[],
        final_consent=ConsentStatus.REFUSED,
        safety_state=SafetyState.PAUSED_FOR_SUPPORT,
        duration_seconds=30.0,
    )
    assert feedback.assessable is False
    assert feedback.communication.rating == CompetencyRating.NOT_ASSESSABLE
    assert feedback.consent.rating == CompetencyRating.NOT_ASSESSABLE
    assert feedback.dignity.rating == CompetencyRating.NOT_ASSESSABLE


@pytest.mark.asyncio
async def test_excellent_feedback_without_shower_consent(rubric):
    fake_llm = FakeLLMProvider(
        handlers={
            "session_feedback": {
                "disclaimer": "old",
                "session_outcome": "Respectful deferral",
                "assessable": True,
                "shower_consented": True,  # Intentionally wrong; evaluator must override
                "duration_seconds": 0,
                "total_student_turns": 0,
                "communication": {
                    "name": "Communication",
                    "rating": "Excellent",
                    "feedback": "Patient listening.",
                    "evidence_quotes": [
                        "That is completely fine",
                        "made up quote not in transcript",
                    ],
                    "improvement_suggestion": "Continue this approach.",
                },
                "consent": {
                    "name": "Consent",
                    "rating": "Excellent",
                    "feedback": "Respected refusal.",
                    "evidence_quotes": ["leave the shower for later"],
                    "improvement_suggestion": "Keep offering clear choices.",
                },
                "dignity": {
                    "name": "Dignity",
                    "rating": "Excellent",
                    "feedback": "Warm and respectful.",
                    "evidence_quotes": ["keep your privacy"],
                    "improvement_suggestion": "Great work.",
                },
                "what_went_well": "Respected Margaret's refusal.",
                "key_improvement": "Offer warm towel option earlier.",
                "better_example_phrase": "I can warm the bathroom whenever you're ready.",
                "evidence_verification_notes": [],
            }
        }
    )
    evaluator = SessionEvaluator(
        rubric=rubric, llm=fake_llm, model="fake-120b", system_prompt="eval"
    )
    transcript = [
        TranscriptEntry(
            turn_index=1,
            speaker="student",
            text="That is completely fine, we can keep your privacy and leave the shower for later.",
        )
    ]
    feedback, _ = await evaluator.evaluate(
        transcript=transcript,
        events=[],
        final_consent=ConsentStatus.REFUSED,
        safety_state=SafetyState.NORMAL,
        duration_seconds=45.0,
    )
    assert feedback.shower_consented is False
    assert feedback.communication.rating == CompetencyRating.EXCELLENT
    assert feedback.consent.rating == CompetencyRating.EXCELLENT
    assert feedback.communication.evidence_quotes == ["That is completely fine"]
    assert len(feedback.evidence_verification_notes) == 1
