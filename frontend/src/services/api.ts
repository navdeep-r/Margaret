import type {
  CreateSessionResponse,
  DiagnosticsResponse,
  EndSessionResponse,
  HealthResponse,
  PauseResponse,
  TurnResponse,
} from '../types/simulation';

const API_BASE = '/api';

async function parseError(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data?.detail === 'string') {
      return data.detail;
    }
  } catch {
    // Ignore non-JSON error body
  }
  return `Request failed (${response.status}).`;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`, { signal });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function createSession(signal?: AbortSignal): Promise<CreateSessionResponse> {
  const res = await fetch(`${API_BASE}/sessions`, {
    method: 'POST',
    signal,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function submitAudioTurn(params: {
  sessionId: string;
  turnId: string;
  audioBlob: Blob;
  filename?: string;
  signal?: AbortSignal;
}): Promise<TurnResponse> {
  const form = new FormData();
  form.append('turn_id', params.turnId);
  form.append('audio', params.audioBlob, params.filename ?? 'utterance.webm');

  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(params.sessionId)}/turns`, {
    method: 'POST',
    body: form,
    signal: params.signal,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function pauseSession(
  sessionId: string,
  reason = 'student_requested',
): Promise<PauseResponse> {
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(sessionId)}/pause`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function endSession(
  sessionId: string,
  skipFeedback = false,
): Promise<EndSessionResponse> {
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(sessionId)}/end`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ skip_feedback: skipFeedback }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function deleteSession(sessionId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
  });
  if (!res.ok && res.status !== 404) {
    throw new Error(await parseError(res));
  }
}

export async function fetchDiagnostics(
  sessionId: string,
  signal?: AbortSignal,
): Promise<DiagnosticsResponse> {
  const res = await fetch(
    `${API_BASE}/sessions/${encodeURIComponent(sessionId)}/diagnostics`,
    { signal },
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}
