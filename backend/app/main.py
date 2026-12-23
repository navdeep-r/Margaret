"""FastAPI application entrypoint and dependency composition root."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.sessions import router as sessions_router
from app.audio.vocal_classifier import SpeechBrainVocalClassifier
from app.core.config import Settings
from app.core.logging import configure_logging
from app.core.rate_limit import SlidingWindowRateLimiter
from app.providers.base import (
    LanguageModelProvider,
    SpeechToTextProvider,
    TextToSpeechProvider,
    VocalAnalysisProvider,
)
from app.providers.cartesia_tts import CartesiaTTSProvider
from app.providers.groq_llm import GroqLLMProvider
from app.providers.groq_stt import GroqSTTProvider
from app.providers.groq_tts import GroqTTSProvider
from app.providers.local_tts import DisabledTTSProvider, KokoroLocalTTSProvider
from app.simulation.behaviour import BehaviourEngine, load_behaviour_rules
from app.simulation.consent import ConsentPolicyEngine
from app.simulation.dialogue import MargaretDialogueGenerator
from app.simulation.evaluator import SessionEvaluator, load_evaluation_rubric
from app.simulation.memory import MemoryEngine
from app.simulation.orchestrator import SimulationOrchestrator
from app.simulation.persona import load_persona_config
from app.simulation.safety import SafetyController
from app.storage.session_store import InMemorySessionStore, SessionStore

logger = logging.getLogger("margaret.app")


def _build_tts_provider(settings: Settings) -> TextToSpeechProvider:
    if settings.tts_provider == "cartesia":
        return CartesiaTTSProvider(
            api_key=settings.cartesia_api_key,
            model=settings.cartesia_model,
            margaret_voice_id=settings.margaret_voice_id,
            coach_voice_id=settings.coach_voice_id,
            timeout_seconds=settings.provider_timeout_seconds,
            max_chars=settings.max_synth_chars_per_turn,
        )
    if settings.tts_provider == "groq":
        return GroqTTSProvider(
            api_key=settings.groq_api_key,
            model=settings.groq_tts_model,
            margaret_voice=settings.groq_tts_voice,
            coach_voice=settings.groq_coach_tts_voice,
            timeout_seconds=settings.provider_timeout_seconds,
        )
    if settings.tts_provider == "local_kokoro":
        return KokoroLocalTTSProvider(
            margaret_voice=settings.kokoro_voice,
            coach_voice=settings.kokoro_coach_voice,
        )
    return DisabledTTSProvider()


def create_app(
    *,
    settings: Settings | None = None,
    stt_provider: SpeechToTextProvider | None = None,
    tts_provider: TextToSpeechProvider | None = None,
    llm_provider: LanguageModelProvider | None = None,
    vocal_provider: VocalAnalysisProvider | None = None,
    session_store: SessionStore | None = None,
) -> FastAPI:
    """Create configured FastAPI app. Supports provider injection for offline tests."""
    cfg = settings or Settings()
    configure_logging(debug=cfg.app_debug)

    persona = load_persona_config(cfg.config_dir)
    rules = load_behaviour_rules(cfg.config_dir)
    rubric = load_evaluation_rubric(cfg.config_dir)

    classifier_prompt = (cfg.prompts_dir / "classifier.txt").read_text(encoding="utf-8")
    dialogue_prompt = (cfg.prompts_dir / "margaret_dialogue.txt").read_text(encoding="utf-8")
    evaluator_prompt = (cfg.prompts_dir / "evaluator.txt").read_text(encoding="utf-8")

    store = session_store or InMemorySessionStore(
        ttl_minutes=cfg.session_ttl_minutes,
        max_session_minutes=cfg.max_session_minutes,
    )
    stt = stt_provider or GroqSTTProvider(
        api_key=cfg.groq_api_key,
        model=cfg.groq_stt_model,
        timeout_seconds=cfg.provider_timeout_seconds,
        max_retries=cfg.provider_max_retries,
    )
    llm = llm_provider or GroqLLMProvider(
        api_key=cfg.groq_api_key,
        timeout_seconds=cfg.provider_timeout_seconds,
        max_retries=cfg.provider_max_retries,
    )
    tts = tts_provider or _build_tts_provider(cfg)
    vocal = vocal_provider or SpeechBrainVocalClassifier(
        enabled=cfg.vocal_analysis_enabled,
        device=cfg.vocal_analysis_device,
        revision=cfg.vocal_analysis_revision,
        timeout_seconds=cfg.vocal_analysis_timeout_seconds,
    )

    behaviour_engine = BehaviourEngine(rules)
    consent_engine = ConsentPolicyEngine(rules.consent_policy)
    memory_engine = MemoryEngine(persona)
    safety_controller = SafetyController()
    evaluator = SessionEvaluator(
        rubric=rubric,
        llm=llm,
        model=cfg.groq_evaluator_model,
        system_prompt=evaluator_prompt,
        max_output_tokens=cfg.max_evaluator_output_tokens,
    )
    dialogue_generator = MargaretDialogueGenerator(
        persona=persona,
        llm=llm,
        model=cfg.groq_dialogue_model,
        system_prompt=dialogue_prompt,
        max_output_tokens=cfg.max_dialogue_output_tokens,
    )

    orchestrator = SimulationOrchestrator(
        settings=cfg,
        persona=persona,
        session_store=store,
        behaviour_engine=behaviour_engine,
        consent_engine=consent_engine,
        memory_engine=memory_engine,
        safety_controller=safety_controller,
        evaluator=evaluator,
        stt_provider=stt,
        tts_provider=tts,
        llm_provider=llm,
        vocal_provider=vocal,
        classifier_prompt=classifier_prompt,
        dialogue_generator=dialogue_generator,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        availability = cfg.provider_availability()
        for name, info in availability.items():
            if name == "vocal_analysis":
                logger.info("Provider %s: enabled=%s device=%s", name, info["enabled"], info["device"])
            elif info.get("configured"):
                logger.info("Provider %s: READY (%s / %s)", name, info["provider"], info["model"])
            else:
                logger.warning("Provider %s: NOT CONFIGURED — %s", name, info.get("reason", ""))
        yield
        logger.info("Margaret backend shutting down; in-memory sessions cleared.")

    app = FastAPI(
        title="Margaret Adaptive AI Care Training Simulator",
        version="0.1.0",
        description="Voice-based healthcare communication training simulator prototype.",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.session_store = store
    app.state.orchestrator = orchestrator
    app.state.rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.rate_limit_requests_per_minute, window_seconds=60.0
    )

    allowed_origins = [o.strip() for o in cfg.frontend_origin.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.exception_handler(Exception)
    async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled server error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal error occurred. Please try again."},
        )

    app.include_router(health_router)
    app.include_router(sessions_router)
    return app


app = create_app()
