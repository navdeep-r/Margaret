# Architecture Overview — Margaret Simulator

## Design Principles
- **Simple modular monolith**: Single FastAPI backend + React/Vite SPA. No databases, microservices, Redis, vector DBs, RAG, or multi-agent frameworks.
- **Provider independence**: External AI vendors sit behind abstract interfaces (`SpeechToTextProvider`, `TextToSpeechProvider`, `LanguageModelProvider`, `VocalAnalysisProvider`, `SessionStore`).
- **Deterministic safety & policy invariants**: The LLM never modifies numerical trust/comfort/reluctance scores, never overrides consent status, and never controls the student distress safety gate.
- **Transient privacy**: Audio and transcripts exist only in memory for the active session, expire automatically, and can be deleted via `DELETE /api/sessions/{id}`.

## Cascaded Voice Pipeline

```
Student Microphone (Browser MediaRecorder + Web Audio API)
        │
        ▼  POST /api/sessions/{id}/turns (multipart audio + turn_id)
In-Memory Audio Validation & Decoding (PyAV -> mono 16 kHz float32, NO loudness normalization)
        │
        ├──► A. Groq Whisper (whisper-large-v3-turbo, verbose_json)
        ├──► B. Local Acoustic Analysis (Librosa + NumPy, speaker-relative baseline)
        └──► C. Optional SpeechBrain Vocal Expression (wav2vec2-IEMOCAP, degraded-mode safe)
        │
        ▼
Layer 1 Deterministic Stop / Distress Check (immediate bypass)
        │
        ▼
Multimodal Behaviour & Safety Classifier (Groq openai/gpt-oss-20b, strict JSON schema)
        │
        ▼
Independent Safety Gate (NORMAL / CHECK_IN / PAUSED_FOR_SUPPORT)
   └─ Classifier failure => CHECK_IN (never fabricates NORMAL)
        │
        ▼  (Version / cancellation check under per-session asyncio.Lock)
Three-Layer Memory Update (Persona + Episodic + Grounded Working Memory)
        │
        ▼
Deterministic Behavioural State Machine (config/behaviour_rules.yaml, bounded + hysteresis)
        │
        ▼
Independent Consent & Dignity Policy Engine (10 hard invariants)
        │
        ▼
Margaret Dialogue Generation (Groq openai/gpt-oss-120b, strict JSON schema)
   └─ Validation (length, action, no leak, no implicit shower consent) + 1 retry / safe fallback
        │
        ▼
Text-to-Speech Synthesis (Cartesia sonic-3.6 | Groq Orpheus | optional Kokoro-82M)
        │
        ▼  (Final version / cancellation check before returning audio)
Transient Base64 Audio + Text Caption Playback in Browser
```

## Cancellation & Concurrency Protection
- **Client side**: Pressing `Pause / I need a break` immediately aborts the active `fetch` via `AbortController`, stops recording, halts playback, and switches to the calm Safety Pause screen before awaiting the backend response.
- **Server side**: `SimulationSession.version` is incremented immediately by `POST /pause` and `POST /end`. In-flight turns verify `session.version == start_version` before mutating state and before returning synthesized audio, preventing delayed replies from leaking after a pause.
- **Idempotency**: Duplicate `turn_id` submissions return the cached response without advancing turn count or mutating state.
