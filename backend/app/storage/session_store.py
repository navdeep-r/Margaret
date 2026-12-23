"""Isolated in-memory SessionStore with TTL expiry, cleanup, locking, and versioned cancellation."""

from __future__ import annotations

import asyncio
import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.core.schemas import (
    BehaviouralState,
    BehaviourEvent,
    SafetyState,
    SessionLifecycle,
    SessionVocalBaseline,
    TranscriptEntry,
    TurnResponse,
    WorkingMemory,
)
from app.core.usage import UsageMetrics


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class SimulationSession:
    """In-memory state for a single isolated fictional simulation session."""

    session_id: str
    state: BehaviouralState
    working_memory: WorkingMemory
    created_at: datetime = field(default_factory=_utc_now)
    last_activity_at: datetime = field(default_factory=_utc_now)
    lifecycle: SessionLifecycle = SessionLifecycle.ACTIVE
    safety_state: SafetyState = SafetyState.NORMAL
    version: int = 0  # Incremented on pause/end to invalidate stale in-flight turns.
    turn_counter: int = 0
    transcript: list[TranscriptEntry] = field(default_factory=list)
    events: list[BehaviourEvent] = field(default_factory=list)
    vocal_baseline: SessionVocalBaseline = field(default_factory=SessionVocalBaseline)
    usage: UsageMetrics = field(default_factory=UsageMetrics)
    processed_turns: dict[str, TurnResponse] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def touch(self) -> None:
        self.last_activity_at = _utc_now()

    def duration_seconds(self) -> float:
        return max(0.0, (_utc_now() - self.created_at).total_seconds())

    def is_expired(self, ttl_minutes: int, max_session_minutes: int) -> bool:
        now = _utc_now()
        idle_expired = (now - self.last_activity_at) > timedelta(minutes=ttl_minutes)
        abs_expired = (now - self.created_at) > timedelta(minutes=max_session_minutes + ttl_minutes)
        return idle_expired or abs_expired


class SessionStore(ABC):
    """Abstract session store interface (default implementation is strictly in-memory)."""

    @abstractmethod
    def create(self, *, state: BehaviouralState, working_memory: WorkingMemory) -> SimulationSession:
        """Create and persist a new isolated session."""

    @abstractmethod
    def get(self, session_id: str) -> SimulationSession | None:
        """Fetch an active (non-expired) session or None."""

    @abstractmethod
    def delete(self, session_id: str) -> bool:
        """Delete session and all associated temporary data."""

    @abstractmethod
    def cleanup_expired(self) -> int:
        """Remove expired sessions and return count deleted."""


class InMemorySessionStore(SessionStore):
    """Thread/async-safe single-process in-memory repository."""

    def __init__(self, ttl_minutes: int = 30, max_session_minutes: int = 10) -> None:
        self.ttl_minutes = ttl_minutes
        self.max_session_minutes = max_session_minutes
        self._sessions: dict[str, SimulationSession] = {}

    def create(self, *, state: BehaviouralState, working_memory: WorkingMemory) -> SimulationSession:
        self.cleanup_expired()
        session_id = secrets.token_urlsafe(24)
        while session_id in self._sessions:
            session_id = secrets.token_urlsafe(24)
        session = SimulationSession(
            session_id=session_id,
            state=state,
            working_memory=working_memory,
        )
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> SimulationSession | None:
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if session.is_expired(self.ttl_minutes, self.max_session_minutes):
            self._sessions.pop(session_id, None)
            return None
        return session

    def delete(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None

    def cleanup_expired(self) -> int:
        expired_ids = [
            sid
            for sid, sess in self._sessions.items()
            if sess.is_expired(self.ttl_minutes, self.max_session_minutes)
        ]
        for sid in expired_ids:
            self._sessions.pop(sid, None)
        return len(expired_ids)

    def active_count(self) -> int:
        self.cleanup_expired()
        return len(self._sessions)
