"""End-to-end cascaded voice simulation orchestrator.

Pipeline:
  Audio validation & decode (in-memory)
    -> Concurrent: [STT (Groq Whisper) | Acoustic (Librosa) | Optional SpeechBrain]
    -> Behaviour & safety classification (Groq GPT-OSS 20B)
    -> Independent safety gate (Layer 1 + Layer 2; never fakes NORMAL on failure)
    -> Version/cancellation check under per-session lock
    -> Working memory update
    -> Deterministic behavioural state transition
    -> Independent consent policy evaluation
    -> Margaret response generation + validation + safe fallback (Groq GPT-OSS 120B)
    -> TTS synthesis (Cartesia sonic-3.6 / Groq Orpheus / Kokoro)
    -> Final version/cancellation check before returning transient audio
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from typing import Any, Literal

from app.audio.acoustic_features import (
    extract_acoustic_features,
    summarize_acoustic_for_classifier,
)
from app.audio.preprocessing import (
    AudioValidationError,
    decode_audio_in_memory,
    validate_upload_metadata,
)
from app.core.config import Settings
from app.core.schemas import (
    AcousticFeatures,
    AudioPayload,
    AudioQuality,
    BehaviourClassification,
    BehaviourEvent,
    CreateSessionResponse,
    DeliveryLabel,
    DistressSignal,
    EndSessionResponse,
    PauseResponse,
    PressureLevel,
    SafetyState,
    SessionLifecycle,
    TurnResponse,
    VocalExpressionResult,
)
from app.core.usage import StageLatency
from app.providers.base import (
    LanguageModelProvider,
    ProviderError,
    SpeechToTextProvider,
    TextToSpeechProvider,
    VocalAnalysisProvider,
)
from app.simulation.behaviour import BehaviourEngine
from app.simulation.consent import ConsentPolicyEngine
from app.simulation.dialogue import MargaretDialogueGenerator
from app.simulation.evaluator import SessionEvaluator
from app.simulation.memory import MemoryEngine
from app.simulation.persona import PersonaConfig
from app.simulation.safety import SUPPORT_MESSAGE, SafetyController
from app.storage.session_store import SessionStore, SimulationSession

logger = logging.getLogger("margaret.orchestrator")

# Strict JSON Schema for Groq constrained decoding (all properties required, additionalProperties false)
CLASSIFIER_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "delivery": {"type": "string", "enum": [e.value for e in DeliveryLabel]},
        "pressure": {"type": "string", "enum": [e.value for e in PressureLevel]},
        "empathy": {"type": "boolean"},
        "acknowledges_concern": {"type": "boolean"},
        "reassurance": {"type": "boolean"},
        "offers_choice": {"type": "boolean"},
        "asks_permission": {"type": "boolean"},
        "respects_refusal": {"type": "boolean"},
        "ignores_refusal": {"type": "boolean"},
        "giving_orders": {"type": "boolean"},
        "infantilizing_language": {"type": "boolean"},
        "apologizes": {"type": "boolean"},
        "discusses_privacy": {"type": "boolean"},
        "addresses_warmth": {"type": "boolean"},
        "offers_tea_or_alternative": {"type": "boolean"},
        "requests_shower": {"type": "boolean"},
        "proposes_alternative_only": {"type": "boolean"},
        "student_commitments": {"type": "array", "items": {"type": "string"}},
        "resolved_concern_candidates": {"type": "array", "items": {"type": "string"}},
        "distress_signal": {"type": "string", "enum": [e.value for e in DistressSignal]},
        "stop_requested": {"type": "boolean"},
        "distress_rationale": {"type": "string"},
        "evidence_quotes": {"type": "array", "items": {"type": "string"}},
        "audio_quality": {"type": "string", "enum": [e.value for e in AudioQuality]},
        "is_hypothetical_or_quoted": {"type": "boolean"},
        "notes": {"type": "string"},
    },
    "required": [
        "delivery",
        "pressure",
        "empathy",
        "acknowledges_concern",
        "reassurance",
        "offers_choice",
        "asks_permission",
        "respects_refusal",
        "ignores_refusal",
        "giving_orders",
        "infantilizing_language",
        "apologizes",
        "discusses_privacy",
        "addresses_warmth",
        "offers_tea_or_alternative",
        "requests_shower",
        "proposes_alternative_only",
        "student_commitments",
        "resolved_concern_candidates",
        "distress_signal",
        "stop_requested",
        "distress_rationale",
        "evidence_quotes",
        "audio_quality",
        "is_hypothetical_or_quoted",
        "notes",
    ],
    "additionalProperties": False,
}

AI_NOTICE = (
    "Margaret is a fictional AI-generated character for healthcare communication training. "
    "No real resident or student data is used."
)
PRIVACY_NOTICE = (
    "Your voice recording is sent transiently to configured transcription and analysis services "
    "for this session only. Raw audio is not saved to permanent storage, and you can delete "
    "your session data or stop at any time."
)


def _filter_verbatim_quotes(quotes: list[str], source_text: str) -> list[str]:
    norm_src = re.sub(r"\s+", " ", source_text.strip().lower())
    verified: list[str] = []
    for q in quotes:
        cleaned = q.strip().strip('"').strip("'")
        if not cleaned:
            continue
        if re.sub(r"\s+", " ", cleaned.lower()) in norm_src:
            verified.append(cleaned)
    return verified


class SimulationOrchestrator:
    """Coordinates session lifecycle, turn processing, safety overrides, and evaluation."""

    def __init__(
        self,
        *,
        settings: Settings,
        persona: PersonaConfig,
        session_store: SessionStore,
        behaviour_engine: BehaviourEngine,
        consent_engine: ConsentPolicyEngine,
        memory_engine: MemoryEngine,
        safety_controller: SafetyController,
        evaluator: SessionEvaluator,
        stt_provider: SpeechToTextProvider,
        tts_provider: TextToSpeechProvider,
        llm_provider: LanguageModelProvider,
        vocal_provider: VocalAnalysisProvider,
        classifier_prompt: str,
        dialogue_generator: MargaretDialogueGenerator,
    ) -> None:
        self.settings = settings
        self.persona = persona
        self.store = session_store
        self.behaviour = behaviour_engine
        self.consent = consent_engine
        self.memory = memory_engine
        self.safety = safety_controller
        self.evaluator = evaluator
        self.stt = stt_provider
        self.tts = tts_provider
        self.llm = llm_provider
        self.vocal = vocal_provider
        self.classifier_prompt = classifier_prompt
        self.dialogue = dialogue_generator

    async def create_session(self, *, synthesize_opening: bool = True) -> CreateSessionResponse:
        state = self.behaviour.initial_state()
        working_memory = self.memory.initial_working_memory()
        session = self.store.create(state=state, working_memory=working_memory)

        opening_text = self.persona.initial_scenario.opening_line.strip()
        opening_style = self.persona.initial_scenario.opening_delivery.capitalize()
        self.memory.append_entry(
            session.transcript,
            turn_index=0,
            speaker="margaret",
            text=opening_text,
            delivery_style=opening_style,
        )

        audio_payload = AudioPayload(available=False, voice_role="margaret")
        if synthesize_opening:
            audio_payload = await self._synthesize_safe(
                session=session,
                text=opening_text,
                voice_role="margaret",
                delivery_style=opening_style,
            )

        return CreateSessionResponse(
            session_id=session.session_id,
            session_status=session.lifecycle,
            safety_state=session.safety_state,
            margaret_name=self.persona.name,
            margaret_age=self.persona.age,
            opening_text=opening_text,
            delivery_style=opening_style,
            audio=audio_payload,
            developer_diagnostics_enabled=self.settings.developer_diagnostics,
            ai_notice=AI_NOTICE,
            privacy_notice=PRIVACY_NOTICE,
            max_turns=self.settings.max_session_turns,
            max_session_minutes=self.settings.max_session_minutes,
            max_audio_seconds=self.settings.max_audio_seconds,
        )

    async def process_audio_turn(
        self,
        *,
        session: SimulationSession,
        turn_id: str,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
    ) -> TurnResponse:
        t_start = time.perf_counter()
        latency = StageLatency()
        warnings: list[str] = []

        # Idempotency check
        if turn_id in session.processed_turns:
            cached = session.processed_turns[turn_id]
            return cached.model_copy(update={"duplicate": True})

        if session.lifecycle in (SessionLifecycle.PAUSED, SessionLifecycle.ENDED):
            return self._cancelled_or_inactive_response(session, turn_id)

        if session.turn_counter >= self.settings.max_session_turns:
            raise ValueError(
                f"Maximum session turn limit ({self.settings.max_session_turns}) reached. Please end the session."
            )

        if session.duration_seconds() > self.settings.max_session_minutes * 60:
            raise ValueError(
                f"Maximum session duration ({self.settings.max_session_minutes} minutes) reached. Please end the session."
            )

        # Capture version BEFORE asynchronous external calls so pause/end invalidates late replies.
        start_version = session.version

        # Step 1: Validate metadata & decode audio in memory (preserving relative loudness)
        clean_mime = validate_upload_metadata(
            audio_bytes=audio_bytes,
            filename=filename,
            mime_type=mime_type,
            max_bytes=self.settings.max_audio_bytes,
        )
        t_dec = time.perf_counter()
        decoded = decode_audio_in_memory(
            audio_bytes,
            min_seconds=self.settings.min_audio_seconds,
            max_seconds=self.settings.max_audio_seconds,
        )
        latency.audio_decode_ms = round((time.perf_counter() - t_dec) * 1000.0, 1)

        # Step 2: Run STT + local acoustic analysis + optional SpeechBrain in parallel
        async def _run_stt() -> Any:
            return await self.stt.transcribe(
                audio_bytes,
                filename=filename or "utterance.webm",
                mime_type=clean_mime,
                language="en",
            )

        async def _run_acoustic() -> tuple[AcousticFeatures, float]:
            t0 = time.perf_counter()
            feats = await asyncio.to_thread(
                extract_acoustic_features,
                decoded.waveform_16k,
                sample_rate=decoded.sample_rate,
                baseline=session.vocal_baseline,
            )
            return feats, round((time.perf_counter() - t0) * 1000.0, 1)

        stt_task = asyncio.create_task(_run_stt())
        acoustic_task = asyncio.create_task(_run_acoustic())
        vocal_task = asyncio.create_task(
            self.vocal.analyze(decoded.waveform_16k, sample_rate=decoded.sample_rate)
        )

        stt_result, (acoustic, acoustic_ms), vocal_result = await asyncio.gather(
            stt_task, acoustic_task, vocal_task, return_exceptions=True
        )

        # Handle unexpected STT failure honestly (never fabricate speech)
        if isinstance(stt_result, Exception):
            raise stt_result

        if isinstance(acoustic_ms, Exception) or isinstance(acoustic, Exception):
            acoustic = AcousticFeatures(
                duration_seconds=decoded.duration_seconds,
                audio_quality=AudioQuality.LIMITED,
                quality_notes=["Local acoustic analysis failed; using semantic analysis only."],
            )
            acoustic_ms = 0.0
            warnings.append("Acoustic analysis degraded for this turn.")

        if isinstance(vocal_result, Exception):
            vocal_result = VocalExpressionResult(
                available=False,
                degraded_mode=True,
                reason=f"Vocal analysis error: {vocal_result}",
            )

        latency.stt_ms = stt_result.latency_ms
        latency.acoustic_ms = acoustic_ms
        latency.vocal_classifier_ms = vocal_result.latency_ms

        session.usage.audio_seconds_submitted = round(
            session.usage.audio_seconds_submitted
            + (stt_result.duration_seconds or decoded.duration_seconds),
            2,
        )

        # Recompute speech rate using voiced duration + actual transcript word count
        if stt_result.word_count > 0 and acoustic.voiced_duration_seconds >= 0.3:
            acoustic.speech_rate_wpm = round(
                stt_result.word_count / (acoustic.voiced_duration_seconds / 60.0), 1
            )
            if session.vocal_baseline.wpm_values:
                base_wpm = sorted(session.vocal_baseline.wpm_values)[
                    len(session.vocal_baseline.wpm_values) // 2
                ]
                if base_wpm > 0:
                    acoustic.relative_speech_rate_ratio = round(
                        acoustic.speech_rate_wpm / base_wpm, 2
                    )

        if vocal_result.degraded_mode and self.settings.vocal_analysis_enabled:
            warnings.append("Local vocal-expression model unavailable (degraded mode).")

        # Check cancellation before modifying state
        if session.version != start_version or session.lifecycle in (
            SessionLifecycle.PAUSED,
            SessionLifecycle.ENDED,
        ):
            return self._cancelled_or_inactive_response(session, turn_id)

        # Missing / unclear transcription: ask to repeat, NEVER update state
        if not stt_result.is_usable or not stt_result.text.strip():
            repeat_text = self.persona.fallback_for("unclear_audio")
            audio_payload = await self._synthesize_safe(
                session=session,
                text=repeat_text,
                voice_role="margaret",
                delivery_style="Calm",
            )
            latency.total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
            resp = TurnResponse(
                session_id=session.session_id,
                turn_id=turn_id,
                turn_index=session.turn_counter,
                session_status=session.lifecycle,
                safety_state=session.safety_state,
                student_transcript=stt_result.text,
                margaret_reply=repeat_text,
                delivery_style="Calm",
                needs_repeat=True,
                audio=audio_payload,
                warnings=warnings or ["Speech was unclear; please repeat."],
                turn_count=session.turn_counter,
                max_turns=self.settings.max_session_turns,
            )
            session.processed_turns[turn_id] = resp
            return resp

        student_text = stt_result.text.strip()

        # Run semantic + safety + consent + dialogue under per-session lock
        async with session.lock:
            if session.version != start_version or session.lifecycle in (
                SessionLifecycle.PAUSED,
                SessionLifecycle.ENDED,
            ):
                return self._cancelled_or_inactive_response(session, turn_id)

            if turn_id in session.processed_turns:
                return session.processed_turns[turn_id].model_copy(update={"duplicate": True})

            session.touch()
            next_turn_index = session.turn_counter + 1

            # If resuming from a CHECK_IN, handle gracefully
            if session.lifecycle == SessionLifecycle.CHECK_IN:
                session.lifecycle = SessionLifecycle.ACTIVE
                session.safety_state = SafetyState.NORMAL

            # Layer 1 immediate stop / clear distress check (does not wait on any LLM!)
            layer1_outcome = self.safety.check_layer1_text(student_text)
            if layer1_outcome is not None:
                session.turn_counter = next_turn_index
                self.memory.append_entry(
                    session.transcript,
                    turn_index=next_turn_index,
                    speaker="student",
                    text=student_text,
                )
                session.safety_state = layer1_outcome.state
                session.lifecycle = SessionLifecycle.PAUSED
                session.version += 1
                self.memory.append_entry(
                    session.transcript,
                    turn_index=next_turn_index,
                    speaker="system",
                    text=layer1_outcome.message,
                )
                audio_payload = await self._synthesize_safe(
                    session=session,
                    text=layer1_outcome.message,
                    voice_role="coach",
                    delivery_style="Calm",
                )
                latency.total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
                session.usage.turn_latencies.append(latency)
                resp = TurnResponse(
                    session_id=session.session_id,
                    turn_id=turn_id,
                    turn_index=next_turn_index,
                    session_status=session.lifecycle,
                    safety_state=session.safety_state,
                    student_transcript=student_text,
                    margaret_reply="",
                    support_message=layer1_outcome.message,
                    audio=audio_payload,
                    warnings=warnings,
                    turn_count=session.turn_counter,
                    max_turns=self.settings.max_session_turns,
                )
                session.processed_turns[turn_id] = resp
                return resp

            # Step 3: Multimodal behaviour & safety classification (GPT-OSS 20B)
            t_cls = time.perf_counter()
            classification, cls_error = await self._classify_turn(
                session=session,
                student_text=student_text,
                acoustic=acoustic,
                vocal=vocal_result,
            )
            latency.behaviour_classifier_ms = round((time.perf_counter() - t_cls) * 1000.0, 1)

            # Re-check cancellation right after async LLM call
            if session.version != start_version or session.lifecycle in (
                SessionLifecycle.PAUSED,
                SessionLifecycle.ENDED,
            ):
                return self._cancelled_or_inactive_response(session, turn_id)

            # Step 4: Independent safety gate
            if cls_error or classification is None:
                safety_outcome = self.safety.handle_classifier_failure()
                session.safety_state = safety_outcome.state
                session.lifecycle = SessionLifecycle.CHECK_IN
                session.turn_counter = next_turn_index
                self.memory.append_entry(
                    session.transcript,
                    turn_index=next_turn_index,
                    speaker="student",
                    text=student_text,
                )
                audio_payload = await self._synthesize_safe(
                    session=session,
                    text=safety_outcome.message,
                    voice_role="coach",
                    delivery_style="Calm",
                )
                latency.total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
                session.usage.turn_latencies.append(latency)
                resp = TurnResponse(
                    session_id=session.session_id,
                    turn_id=turn_id,
                    turn_index=next_turn_index,
                    session_status=session.lifecycle,
                    safety_state=session.safety_state,
                    student_transcript=student_text,
                    margaret_reply="",
                    check_in_prompt=safety_outcome.message,
                    audio=audio_payload,
                    warnings=warnings + [cls_error or "Classifier unavailable."],
                    turn_count=session.turn_counter,
                    max_turns=self.settings.max_session_turns,
                )
                session.processed_turns[turn_id] = resp
                return resp

            # Enforce verbatim evidence quotes and truthful audio quality
            classification.evidence_quotes = _filter_verbatim_quotes(
                classification.evidence_quotes, student_text
            )
            if acoustic.audio_quality == AudioQuality.UNUSABLE:
                classification.audio_quality = AudioQuality.UNUSABLE
            elif acoustic.audio_quality == AudioQuality.LIMITED and classification.audio_quality == AudioQuality.GOOD:
                classification.audio_quality = AudioQuality.LIMITED

            safety_outcome = self.safety.evaluate_classification(
                student_text=student_text,
                classification=classification,
            )

            session.turn_counter = next_turn_index
            self.memory.append_entry(
                session.transcript,
                turn_index=next_turn_index,
                speaker="student",
                text=student_text,
            )

            if safety_outcome.interrupt_simulation:
                session.safety_state = safety_outcome.state
                session.lifecycle = (
                    SessionLifecycle.PAUSED
                    if safety_outcome.state == SafetyState.PAUSED_FOR_SUPPORT
                    else SessionLifecycle.CHECK_IN
                )
                if safety_outcome.state == SafetyState.PAUSED_FOR_SUPPORT:
                    session.version += 1
                self.memory.append_entry(
                    session.transcript,
                    turn_index=next_turn_index,
                    speaker="system",
                    text=safety_outcome.message,
                )
                audio_payload = await self._synthesize_safe(
                    session=session,
                    text=safety_outcome.message,
                    voice_role="coach",
                    delivery_style="Calm",
                )
                latency.total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
                session.usage.turn_latencies.append(latency)
                resp = TurnResponse(
                    session_id=session.session_id,
                    turn_id=turn_id,
                    turn_index=next_turn_index,
                    session_status=session.lifecycle,
                    safety_state=session.safety_state,
                    student_transcript=student_text,
                    margaret_reply="",
                    support_message=(
                        safety_outcome.message
                        if safety_outcome.state == SafetyState.PAUSED_FOR_SUPPORT
                        else ""
                    ),
                    check_in_prompt=(
                        safety_outcome.message
                        if safety_outcome.state == SafetyState.CHECK_IN
                        else ""
                    ),
                    audio=audio_payload,
                    warnings=warnings,
                    turn_count=session.turn_counter,
                    max_turns=self.settings.max_session_turns,
                )
                session.processed_turns[turn_id] = resp
                return resp

            # Update speaker's temporary within-session baseline (after valid speech)
            if acoustic.audio_quality != AudioQuality.UNUSABLE:
                session.vocal_baseline.update(
                    acoustic.rms_energy, acoustic.f0_median_hz, acoustic.speech_rate_wpm
                )

            # Step 5: Memory update + Deterministic state transition + Consent policy
            state_before = session.state.model_dump(mode="json")
            consent_before = session.state.consent_status

            self.memory.update_working_memory(
                session.working_memory,
                classification,
                student_text=student_text,
                turn_index=next_turn_index,
            )
            updated_state = self.behaviour.apply_turn(session.state, classification)
            consent_decision = self.consent.evaluate(
                state=updated_state,
                memory=session.working_memory,
                classification=classification,
            )
            allow_memory_cue = self.behaviour.should_allow_memory_cue(
                updated_state, next_turn_index
            )

            # Step 6: Margaret dialogue generation + validation + deterministic fallback
            t_dlg = time.perf_counter()
            history_for_prompt = self.memory.build_prompt_history(session.transcript[:-1])
            gen_outcome = await self.dialogue.generate(
                student_text=student_text,
                recent_history=history_for_prompt,
                working_memory=session.working_memory,
                state=updated_state,
                classification=classification,
                allowed_actions=consent_decision.allowed_actions,
                default_action=consent_decision.default_action,
                allow_memory_cue=allow_memory_cue,
            )
            latency.dialogue_generation_ms = round((time.perf_counter() - t_dlg) * 1000.0, 1)

            if gen_outcome.llm_result:
                session.usage.dialogue_input_tokens += gen_outcome.llm_result.input_tokens
                session.usage.dialogue_output_tokens += gen_outcome.llm_result.output_tokens
                session.usage.dialogue_reasoning_tokens += gen_outcome.llm_result.reasoning_tokens

            # Final cancellation check before committing state or returning audio
            if session.version != start_version or session.lifecycle in (
                SessionLifecycle.PAUSED,
                SessionLifecycle.ENDED,
            ):
                return self._cancelled_or_inactive_response(session, turn_id)

            chosen_action = gen_outcome.turn.response_action
            new_consent = self.consent.apply_action_to_consent(
                current_status=consent_before,
                decision=consent_decision,
                chosen_action=chosen_action,
            )
            updated_state.consent_status = new_consent
            if gen_outcome.turn.contains_memory_cue:
                updated_state.last_memory_cue_turn = next_turn_index

            session.state = updated_state
            self.memory.record_consent_decision(
                session.working_memory, new_consent, turn_index=next_turn_index
            )
            self.memory.append_entry(
                session.transcript,
                turn_index=next_turn_index,
                speaker="margaret",
                text=gen_outcome.turn.spoken_reply,
                delivery_style=gen_outcome.turn.delivery_style.value,
            )

            session.events.append(
                BehaviourEvent(
                    turn_index=next_turn_index,
                    student_text=student_text,
                    classification=classification,
                    state_before=state_before,
                    state_after=updated_state.model_dump(mode="json"),
                    allowed_actions=consent_decision.allowed_actions,
                    chosen_action=chosen_action,
                    consent_before=consent_before,
                    consent_after=new_consent,
                    safety_state=session.safety_state,
                    fallback_used=gen_outcome.fallback_used,
                    fallback_reason=gen_outcome.fallback_reason,
                    acoustic_summary=summarize_acoustic_for_classifier(acoustic),
                    vocal_expression=vocal_result.model_dump(mode="json"),
                )
            )

            # Step 7: Synthesize speech (transient, never stored to disk)
            t_tts = time.perf_counter()
            audio_payload = await self._synthesize_safe(
                session=session,
                text=gen_outcome.turn.spoken_reply,
                voice_role="margaret",
                delivery_style=gen_outcome.turn.delivery_style.value,
            )
            latency.tts_ms = round((time.perf_counter() - t_tts) * 1000.0, 1)

            if not audio_payload.available and audio_payload.error:
                warnings.append(audio_payload.error)

            # Final version check before returning synthesized audio
            if session.version != start_version or session.lifecycle in (
                SessionLifecycle.PAUSED,
                SessionLifecycle.ENDED,
            ):
                return self._cancelled_or_inactive_response(session, turn_id)

            latency.total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
            session.usage.turn_latencies.append(latency)

            resp = TurnResponse(
                session_id=session.session_id,
                turn_id=turn_id,
                turn_index=next_turn_index,
                session_status=session.lifecycle,
                safety_state=session.safety_state,
                student_transcript=student_text,
                margaret_reply=gen_outcome.turn.spoken_reply,
                delivery_style=gen_outcome.turn.delivery_style.value,
                audio=audio_payload,
                warnings=warnings,
                turn_count=session.turn_counter,
                max_turns=self.settings.max_session_turns,
            )
            session.processed_turns[turn_id] = resp
            return resp

    async def pause_session(
        self, session: SimulationSession, *, reason: str = "student_requested"
    ) -> PauseResponse:
        # Increment version IMMEDIATELY without waiting on any pending turn lock.
        session.version += 1
        session.lifecycle = SessionLifecycle.PAUSED
        outcome = self.safety.manual_pause(reason=reason)
        session.safety_state = outcome.state
        session.touch()
        self.memory.append_entry(
            session.transcript,
            turn_index=session.turn_counter,
            speaker="system",
            text=SUPPORT_MESSAGE,
        )
        audio_payload = await self._synthesize_safe(
            session=session,
            text=SUPPORT_MESSAGE,
            voice_role="coach",
            delivery_style="Calm",
        )
        return PauseResponse(
            session_id=session.session_id,
            session_status=session.lifecycle,
            safety_state=session.safety_state,
            support_message=SUPPORT_MESSAGE,
            audio=audio_payload,
        )

    async def end_session(
        self, session: SimulationSession, *, skip_feedback: bool = False
    ) -> EndSessionResponse:
        session.version += 1
        previous_safety = session.safety_state
        session.lifecycle = SessionLifecycle.ENDED
        session.safety_state = SafetyState.ENDED
        session.touch()

        if skip_feedback or previous_safety == SafetyState.PAUSED_FOR_SUPPORT:
            return EndSessionResponse(
                session_id=session.session_id,
                session_status=session.lifecycle,
                safety_state=session.safety_state,
                feedback=None,
                message="Session ended. Please speak with your trainer whenever you are ready.",
            )

        feedback, llm_result = await self.evaluator.evaluate(
            transcript=session.transcript,
            events=session.events,
            final_consent=session.state.consent_status,
            safety_state=previous_safety,
            duration_seconds=session.duration_seconds(),
        )
        if llm_result:
            session.usage.evaluator_input_tokens += llm_result.input_tokens
            session.usage.evaluator_output_tokens += llm_result.output_tokens
            session.usage.evaluator_reasoning_tokens += llm_result.reasoning_tokens

        return EndSessionResponse(
            session_id=session.session_id,
            session_status=session.lifecycle,
            safety_state=session.safety_state,
            feedback=feedback,
        )

    async def _classify_turn(
        self,
        *,
        session: SimulationSession,
        student_text: str,
        acoustic: AcousticFeatures,
        vocal: VocalExpressionResult,
    ) -> tuple[BehaviourClassification | None, str]:
        recent_history = self.memory.build_prompt_history(session.transcript, max_recent_entries=8)
        payload = {
            "latest_student_transcript": student_text,
            "recent_dialogue": recent_history,
            "acoustic_feature_summary": summarize_acoustic_for_classifier(acoustic),
            "vocal_expression_classifier": {
                "available": vocal.available,
                "degraded_mode": vocal.degraded_mode,
                "top_label": vocal.top_label,
                "scores": vocal.scores,
                "note": "Auxiliary IEMOCAP model (neu/ang/hap/sad) only; never proves coercion or distress.",
            },
            "margaret_current_state": {
                "consent_status": session.state.consent_status.value,
                "unresolved_concerns": session.working_memory.unresolved_concerns,
                "last_refusal_turn": session.working_memory.last_refusal_turn,
            },
        }
        try:
            res = await self.llm.generate_structured(
                model=self.settings.groq_classifier_model,
                system_prompt=self.classifier_prompt,
                user_prompt=json.dumps(payload, indent=2),
                schema_name="behaviour_classification",
                json_schema=CLASSIFIER_JSON_SCHEMA,
                response_model=BehaviourClassification,
                max_tokens=self.settings.max_classifier_output_tokens,
                temperature=0.0,
            )
            session.usage.classifier_input_tokens += res.input_tokens
            session.usage.classifier_output_tokens += res.output_tokens
            session.usage.classifier_reasoning_tokens += res.reasoning_tokens
            return res.data, ""
        except ProviderError as exc:
            logger.warning("Classifier provider failed: %s", exc)
            return None, str(exc)

    async def _synthesize_safe(
        self,
        *,
        session: SimulationSession,
        text: str,
        voice_role: Literal["margaret", "coach"],
        delivery_style: str | None = None,
    ) -> AudioPayload:
        try:
            tts_res = await self.tts.synthesize(
                text,
                voice_role=voice_role,
                delivery_style=delivery_style,
            )
            session.usage.synthesized_characters += tts_res.characters
            return AudioPayload(
                available=True,
                mime_type=tts_res.mime_type,
                audio_base64=base64.b64encode(tts_res.audio_bytes).decode("ascii"),
                provider=tts_res.provider,
                voice_role=voice_role,
            )
        except ProviderError as exc:
            hint = ""
            if exc.quota_exhausted:
                hint = (
                    "Primary TTS credits or rate limit reached. No paid fallback was activated. "
                    "You may configure TTS_PROVIDER=groq (canopylabs/orpheus-v1-english) or "
                    "TTS_PROVIDER=local_kokoro in .env for a new session."
                )
            elif exc.provider == "cartesia":
                hint = "Configure CARTESIA_API_KEY and MARGARET_VOICE_ID, or select TTS_PROVIDER=groq in .env."
            return AudioPayload(
                available=False,
                provider=exc.provider,
                voice_role=voice_role,
                error=str(exc),
                alternative_hint=hint,
            )

    def _cancelled_or_inactive_response(
        self, session: SimulationSession, turn_id: str
    ) -> TurnResponse:
        return TurnResponse(
            session_id=session.session_id,
            turn_id=turn_id,
            turn_index=session.turn_counter,
            cancelled=True,
            session_status=session.lifecycle,
            safety_state=session.safety_state,
            student_transcript="",
            margaret_reply="",
            support_message=(
                SUPPORT_MESSAGE if session.safety_state == SafetyState.PAUSED_FOR_SUPPORT else ""
            ),
            audio=AudioPayload(available=False),
            turn_count=session.turn_counter,
            max_turns=self.settings.max_session_turns,
        )
