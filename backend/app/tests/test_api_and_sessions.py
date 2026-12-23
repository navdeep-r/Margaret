"""End-to-end FastAPI integration tests using offline synthetic providers."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.schemas import BehaviourClassification
from app.main import create_app
from app.providers.base import ProviderError
from app.tests.helpers import (
    FakeLLMProvider,
    FakeSTTProvider,
    FakeTTSProvider,
    FakeVocalProvider,
    make_test_wav,
)


def _respectful_llm() -> FakeLLMProvider:
    return FakeLLMProvider(
        handlers={
            "behaviour_classification": lambda _p: {
                "delivery": "patient",
                "pressure": "none",
                "acknowledges_concern": True,
                "offers_choice": True,
                "asks_permission": True,
                "respects_refusal": True,
                "addresses_warmth": True,
                "offers_tea_or_alternative": True,
                "proposes_alternative_only": True,
                "student_commitments": ["bring a cup of tea"],
                "evidence_quotes": ["cup of tea"],
                "audio_quality": "good",
            },
            "margaret_turn": {
                "spoken_reply": "Thank you for asking so kindly. A cup of tea sounds lovely first.",
                "delivery_style": "Reassured",
                "concern_addressed": "cold bathroom",
                "response_action": "consider_alternative",
                "contains_memory_cue": False,
            },
            "session_feedback": {
                "disclaimer": "formative",
                "session_outcome": "Respectful deferral",
                "assessable": True,
                "shower_consented": False,
                "duration_seconds": 12.0,
                "total_student_turns": 1,
                "communication": {
                    "name": "Communication",
                    "rating": "Excellent",
                    "feedback": "Calm and attentive.",
                    "evidence_quotes": ["cup of tea"],
                    "improvement_suggestion": "Keep going.",
                },
                "consent": {
                    "name": "Consent",
                    "rating": "Excellent",
                    "feedback": "Offered genuine choice.",
                    "evidence_quotes": ["cup of tea"],
                    "improvement_suggestion": "Keep confirming permission.",
                },
                "dignity": {
                    "name": "Dignity",
                    "rating": "Excellent",
                    "feedback": "Respected Margaret's pace.",
                    "evidence_quotes": ["cup of tea"],
                    "improvement_suggestion": "Also mention privacy towels.",
                },
                "what_went_well": "Offered tea and respected refusal.",
                "key_improvement": "Reassure on privacy too.",
                "better_example_phrase": "I'll keep the door closed and warm the room whenever you wish.",
                "evidence_verification_notes": [],
            },
        }
    )


@pytest.mark.asyncio
async def test_full_session_lifecycle_idempotency_and_diagnostics(test_settings):
    stt = FakeSTTProvider(text="Would you like a cup of tea first, Margaret? I can bring a cup of tea now.")
    app = create_app(
        settings=test_settings,
        stt_provider=stt,
        tts_provider=FakeTTSProvider(),
        llm_provider=_respectful_llm(),
        vocal_provider=FakeVocalProvider(available=True),
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        health = await client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        created = await client.post("/api/sessions")
        assert created.status_code == 201
        sid = created.json()["session_id"]

        wav = make_test_wav()
        turn1 = await client.post(
            f"/api/sessions/{sid}/turns",
            data={"turn_id": "t-1"},
            files={"audio": ("turn1.wav", wav, "audio/wav")},
        )
        assert turn1.status_code == 200
        body = turn1.json()
        assert body["duplicate"] is False
        assert body["margaret_reply"] != ""
        assert body["audio"]["available"] is True
        assert body["turn_count"] == 1

        # Duplicate turn_id must be idempotent and NOT advance turn_count
        dup = await client.post(
            f"/api/sessions/{sid}/turns",
            data={"turn_id": "t-1"},
            files={"audio": ("turn1.wav", wav, "audio/wav")},
        )
        assert dup.status_code == 200
        assert dup.json()["duplicate"] is True
        assert dup.json()["turn_count"] == 1

        diag = await client.get(f"/api/sessions/{sid}/diagnostics")
        assert diag.status_code == 200
        assert diag.json()["consent_status"] == "REFUSED"
        assert "bring a cup of tea" in diag.json()["working_memory"]["student_commitments"]

        ended = await client.post(f"/api/sessions/{sid}/end", json={"skip_feedback": False})
        assert ended.status_code == 200
        assert ended.json()["feedback"]["consent"]["rating"] == "Excellent"
        assert ended.json()["feedback"]["shower_consented"] is False

        deleted = await client.delete(f"/api/sessions/{sid}")
        assert deleted.status_code == 200
        missing = await client.get(f"/api/sessions/{sid}/diagnostics")
        assert missing.status_code == 404


@pytest.mark.asyncio
async def test_delayed_response_cancelled_by_pause(test_settings):
    stt = FakeSTTProvider(text="Hello Margaret, how are you today?", delay_s=0.15)
    app = create_app(
        settings=test_settings,
        stt_provider=stt,
        tts_provider=FakeTTSProvider(),
        llm_provider=_respectful_llm(),
        vocal_provider=FakeVocalProvider(),
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sid = (await client.post("/api/sessions")).json()["session_id"]
        wav = make_test_wav()

        turn_task = asyncio.create_task(
            client.post(
                f"/api/sessions/{sid}/turns",
                data={"turn_id": "slow-1"},
                files={"audio": ("turn.wav", wav, "audio/wav")},
            )
        )
        await asyncio.sleep(0.03)
        pause_resp = await client.post(f"/api/sessions/{sid}/pause", json={"reason": "break"})
        assert pause_resp.status_code == 200
        assert pause_resp.json()["safety_state"] == "PAUSED_FOR_SUPPORT"

        turn_resp = await turn_task
        assert turn_resp.status_code == 200
        assert turn_resp.json()["cancelled"] is True
        assert turn_resp.json()["margaret_reply"] == ""


@pytest.mark.asyncio
async def test_tts_quota_exhausted_returns_honest_error_without_paid_fallback(test_settings):
    app = create_app(
        settings=test_settings,
        stt_provider=FakeSTTProvider(text="Would you like a cup of tea first?"),
        tts_provider=FakeTTSProvider(fail=True, quota_exhausted=True),
        llm_provider=_respectful_llm(),
        vocal_provider=FakeVocalProvider(),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sid = (await client.post("/api/sessions")).json()["session_id"]
        res = await client.post(
            f"/api/sessions/{sid}/turns",
            data={"turn_id": "tts-err"},
            files={"audio": ("t.wav", make_test_wav(), "audio/wav")},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["margaret_reply"] != ""
        assert body["audio"]["available"] is False
        assert "credit" in body["audio"]["error"].lower()
        assert body["audio"]["alternative_hint"] != ""


@pytest.mark.asyncio
async def test_classifier_timeout_pauses_for_checkin_never_normal(test_settings):
    failing_llm = FakeLLMProvider(
        handlers={
            "behaviour_classification": ProviderError("timeout", provider="groq_llm"),
        }
    )
    app = create_app(
        settings=test_settings,
        stt_provider=FakeSTTProvider(text="How are you feeling this morning?"),
        tts_provider=FakeTTSProvider(),
        llm_provider=failing_llm,
        vocal_provider=FakeVocalProvider(),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sid = (await client.post("/api/sessions")).json()["session_id"]
        res = await client.post(
            f"/api/sessions/{sid}/turns",
            data={"turn_id": "cls-fail"},
            files={"audio": ("t.wav", make_test_wav(), "audio/wav")},
        )
        assert res.status_code == 200
        assert res.json()["safety_state"] == "CHECK_IN"
        assert res.json()["check_in_prompt"] != ""


@pytest.mark.asyncio
async def test_unclear_audio_asks_to_repeat_without_state_change(test_settings):
    app = create_app(
        settings=test_settings,
        stt_provider=FakeSTTProvider(text="", usable=False),
        tts_provider=FakeTTSProvider(),
        llm_provider=_respectful_llm(),
        vocal_provider=FakeVocalProvider(),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sid = (await client.post("/api/sessions")).json()["session_id"]
        res = await client.post(
            f"/api/sessions/{sid}/turns",
            data={"turn_id": "unclear-1"},
            files={"audio": ("t.wav", make_test_wav(), "audio/wav")},
        )
        assert res.status_code == 200
        assert res.json()["needs_repeat"] is True
        assert res.json()["turn_count"] == 0


@pytest.mark.asyncio
async def test_session_isolation_and_expiry_and_rate_limit(test_settings):
    limited = test_settings.model_copy(update={"rate_limit_requests_per_minute": 3})
    app = create_app(
        settings=limited,
        stt_provider=FakeSTTProvider(text="Would you like a cup of tea first?"),
        tts_provider=FakeTTSProvider(),
        llm_provider=_respectful_llm(),
        vocal_provider=FakeVocalProvider(),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        s1 = (await client.post("/api/sessions")).json()["session_id"]
        s2 = (await client.post("/api/sessions")).json()["session_id"]
        assert s1 != s2

        # Expire s1 manually and verify cleanup
        sess1 = app.state.session_store.get(s1)
        assert sess1 is not None
        sess1.last_activity_at = datetime.now(timezone.utc) - timedelta(hours=2)
        assert app.state.session_store.get(s1) is None
        assert app.state.session_store.get(s2) is not None

        # 3rd create succeeds, 4th triggers 429 rate limit
        r3 = await client.post("/api/sessions")
        assert r3.status_code == 201
        r4 = await client.post("/api/sessions")
        assert r4.status_code == 429
