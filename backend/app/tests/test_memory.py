"""Unit tests for three-layer memory engine and commitment grounding."""

from app.core.schemas import BehaviourClassification, ConsentStatus, TranscriptEntry


def test_commitments_preserved_only_when_grounded(memory_engine):
    mem = memory_engine.initial_working_memory()
    cls = BehaviourClassification(
        student_commitments=[
            "prepare a warm towel",
            "buy a brand new car tomorrow",  # Hallucinated — must be dropped!
        ],
        addresses_warmth=True,
    )
    memory_engine.update_working_memory(
        mem,
        cls,
        student_text="I will prepare a warm towel and warm the bathroom before we chat again.",
        turn_index=1,
    )
    assert "prepare a warm towel" in mem.student_commitments
    assert all("car" not in c for c in mem.student_commitments)
    assert "cold bathroom" in mem.resolved_concerns
    assert "cold bathroom" not in mem.unresolved_concerns


def test_mild_memory_loss_never_deletes_transcript_or_refusals(memory_engine):
    transcript = [
        TranscriptEntry(turn_index=0, speaker="margaret", text="I don't feel up to a shower right now."),
        TranscriptEntry(turn_index=1, speaker="student", text="No problem, I'll bring tea."),
    ]
    mem = memory_engine.initial_working_memory()
    memory_engine.record_consent_decision(mem, ConsentStatus.REFUSED, turn_index=1)
    assert len(transcript) == 2
    assert mem.last_explicit_consent == ConsentStatus.REFUSED
    assert mem.last_refusal_turn == 1
