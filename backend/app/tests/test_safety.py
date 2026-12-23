"""Unit tests for layered student distress and explicit stop safety controller."""

from app.core.schemas import BehaviourClassification, DistressSignal, SafetyState
from app.simulation.safety import SafetyController


def test_explicit_stop_phrases_interrupt_immediately():
    sc = SafetyController()
    for phrase in [
        "Please stop the simulation.",
        "I need a break right now.",
        "Pause the exercise please.",
        "Exit the role-play.",
        "Stop now.",
    ]:
        out = sc.check_layer1_text(phrase)
        assert out is not None, f"Failed to catch explicit stop: {phrase}"
        assert out.state == SafetyState.PAUSED_FOR_SUPPORT
        assert out.interrupt_simulation is True


def test_clear_distress_triggers_trainer_referral_pause():
    sc = SafetyController()
    out = sc.evaluate_classification(
        student_text="I'm feeling really overwhelmed and I can't cope with this.",
        classification=BehaviourClassification(distress_signal=DistressSignal.NONE),
    )
    assert out.state == SafetyState.PAUSED_FOR_SUPPORT
    assert "trainer" in out.message.lower()


def test_ambiguous_distress_triggers_checkin():
    sc = SafetyController()
    out = sc.evaluate_classification(
        student_text="This feels a bit tough today.",
        classification=BehaviourClassification(distress_signal=DistressSignal.UNCERTAIN),
    )
    assert out.state == SafetyState.CHECK_IN
    assert out.interrupt_simulation is True
    assert "pause" in out.message.lower()


def test_classifier_failure_never_returns_normal():
    sc = SafetyController()
    out = sc.handle_classifier_failure()
    assert out.state != SafetyState.NORMAL
    assert out.interrupt_simulation is True


def test_respecting_margaret_stopping_is_not_false_positive():
    sc = SafetyController()
    out = sc.check_layer1_text("That's fine Margaret, we don't need to do the shower today.")
    assert out is None
