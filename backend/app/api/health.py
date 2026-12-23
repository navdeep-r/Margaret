"""Health and provider readiness endpoint (never exposes API keys or secrets)."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def get_health(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    store = request.app.state.session_store
    return {
        "status": "ok",
        "environment": settings.app_env,
        "active_sessions": store.active_count(),
        "developer_diagnostics_enabled": settings.developer_diagnostics,
        "providers": settings.provider_availability(),
        "limits": {
            "max_session_turns": settings.max_session_turns,
            "max_session_minutes": settings.max_session_minutes,
            "max_audio_seconds": settings.max_audio_seconds,
            "max_audio_bytes": settings.max_audio_bytes,
            "allow_paid_fallback": settings.allow_paid_fallback,
        },
    }
