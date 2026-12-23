"""Session lifecycle, audio turn submission, safety pause, end, delete, and diagnostics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status

from app.audio.preprocessing import AudioValidationError
from app.core.schemas import (
    CreateSessionResponse,
    DiagnosticsResponse,
    EndSessionRequest,
    EndSessionResponse,
    PauseRequest,
    PauseResponse,
    TurnResponse,
)
from app.providers.base import ProviderError

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _get_session_or_404(request: Request, session_id: str):
    store = request.app.state.session_store
    session = store.get(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found or has expired.",
        )
    return session


def _check_rate_limit(request: Request, scope: str) -> None:
    limiter = request.app.state.rate_limiter
    client_ip = request.client.host if request.client else "unknown"
    key = f"{scope}:{client_ip}"
    if not limiter.allow(key):
        retry_after = limiter.retry_after_seconds(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Please retry in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


@router.post("", response_model=CreateSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(request: Request) -> CreateSessionResponse:
    _check_rate_limit(request, "create")
    orchestrator = request.app.state.orchestrator
    return await orchestrator.create_session(synthesize_opening=True)


@router.post("/{session_id}/turns", response_model=TurnResponse)
async def submit_turn(
    request: Request,
    session_id: str,
    turn_id: str = Form(..., min_length=1, max_length=128),
    audio: UploadFile = File(...),
) -> TurnResponse:
    _check_rate_limit(request, "turn")
    session = _get_session_or_404(request, session_id)
    settings = request.app.state.settings
    orchestrator = request.app.state.orchestrator

    # Read up to max_audio_bytes + 1 to enforce size limit before loading unbounded uploads.
    audio_bytes = await audio.read(settings.max_audio_bytes + 1)
    if len(audio_bytes) > settings.max_audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio upload exceeds maximum allowed size ({settings.max_audio_bytes // (1024 * 1024)} MB).",
        )

    try:
        return await orchestrator.process_audio_turn(
            session=session,
            turn_id=turn_id,
            audio_bytes=audio_bytes,
            filename=audio.filename or "utterance.webm",
            mime_type=audio.content_type or "audio/webm",
        )
    except AudioValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ProviderError as exc:
        code = (
            status.HTTP_429_TOO_MANY_REQUESTS
            if exc.quota_exhausted
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.post("/{session_id}/pause", response_model=PauseResponse)
async def pause_session(
    request: Request,
    session_id: str,
    body: PauseRequest | None = None,
) -> PauseResponse:
    session = _get_session_or_404(request, session_id)
    orchestrator = request.app.state.orchestrator
    reason = body.reason if body else "student_requested"
    return await orchestrator.pause_session(session, reason=reason)


@router.post("/{session_id}/end", response_model=EndSessionResponse)
async def end_session(
    request: Request,
    session_id: str,
    body: EndSessionRequest | None = None,
) -> EndSessionResponse:
    session = _get_session_or_404(request, session_id)
    orchestrator = request.app.state.orchestrator
    skip_feedback = body.skip_feedback if body else False
    return await orchestrator.end_session(session, skip_feedback=skip_feedback)


@router.delete("/{session_id}", status_code=status.HTTP_200_OK)
async def delete_session(request: Request, session_id: str) -> dict[str, object]:
    store = request.app.state.session_store
    deleted = store.delete(session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found or already deleted.",
        )
    return {"deleted": True, "session_id": session_id}


@router.get("/{session_id}/diagnostics", response_model=DiagnosticsResponse)
async def get_diagnostics(request: Request, session_id: str) -> DiagnosticsResponse:
    settings = request.app.state.settings
    if not settings.developer_diagnostics:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developer diagnostics are disabled. Set DEVELOPER_DIAGNOSTICS=true to enable.",
        )
    session = _get_session_or_404(request, session_id)
    return DiagnosticsResponse(
        session_id=session.session_id,
        session_status=session.lifecycle,
        safety_state=session.safety_state,
        consent_status=session.state.consent_status,
        simulated_state=session.state,
        working_memory=session.working_memory,
        providers=settings.provider_availability(),
        usage={
            **session.usage.model_dump(mode="json"),
            "latency_summary": session.usage.latency_summary(),
            "estimated_cost_usd": session.usage.estimate_cost_usd(settings),
        },
        events=[ev.model_dump(mode="json") for ev in session.events],
    )
