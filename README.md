# Margaret — Adaptive AI Care Training Simulator

A functional voice-based healthcare communication training simulator prototype. Students speak with **Margaret**, a fictional 82-year-old care-home resident with mild memory loss who is initially reluctant to have a morning shower.

> **Important:** Margaret is a fictional AI-generated character. No real student or resident data is used. Success does **not** mean persuading Margaret to have a shower—respecting her refusal can earn excellent formative feedback.

## Stack
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, Lucide React, MediaRecorder, Web Audio API
- **Backend:** Python 3.12 (3.11+ supported), FastAPI, Uvicorn, Pydantic v2, PyAV, Librosa, NumPy
- **Speech-to-Text:** Groq `whisper-large-v3-turbo` (optional offline: Faster Whisper)
- **Behaviour & Safety Classifier:** Groq `openai/gpt-oss-20b` (strict JSON schema)
- **Dialogue & Feedback Evaluator:** Groq `openai/gpt-oss-120b` (strict JSON schema)
- **Local Vocal Expression (optional):** SpeechBrain `speechbrain/emotion-recognition-wav2vec2-IEMOCAP`
- **Text-to-Speech:** Cartesia `sonic-3.6` (primary), Groq `canopylabs/orpheus-v1-english` (alternative), Kokoro-82M (optional offline)

## Configuration

Copy `.env.example` to `.env` at the repository root and set your server-side keys:

```powershell
Copy-Item .env.example .env
```

Required for full live voice mode:
- `GROQ_API_KEY` — from https://console.groq.com
- `CARTESIA_API_KEY`, `MARGARET_VOICE_ID`, and optionally `COACH_VOICE_ID` — from https://play.cartesia.ai *(or set `TTS_PROVIDER=groq` to use Groq Orpheus English with `GROQ_TTS_VOICE=diana`)*

Never place backend API keys in frontend environment variables. Note that Cartesia free-tier usage is subject to its licensing terms.

## Installation & Running Locally

### 1. Backend (Python 3.12)
```powershell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Optional local ML models (SpeechBrain vocal expression / Faster Whisper / Kokoro-82M): see `backend/requirements-optional.txt`.

Start the FastAPI backend:
```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```powershell
Set-Location frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

## Running Automated Tests (Offline — No Live API Calls)
```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -v
```

Frontend typecheck & production build:
```powershell
Set-Location frontend
npm run build
```

Generate synthetic audio fixtures:
```powershell
backend\.venv\Scripts\python.exe fixtures\synthetic_audio\generate_fixtures.py
```

## Documentation
- [docs/architecture.md](docs/architecture.md) — Cascaded pipeline, invariants, and cancellation model
- [docs/design-note.md](docs/design-note.md) — One-page design note
- [docs/demo-script.md](docs/demo-script.md) — Timed 3-minute demo script and recording instructions
- [docs/testing-report.md](docs/testing-report.md) — Actual executed test results and limitations
