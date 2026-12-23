# Testing Report — Margaret Adaptive AI Care Training Simulator

> All results below are **actual executed measurements** from this workspace using offline deterministic tests and synthetic WAV fixtures. No live paid API calls, clinical evaluations, or fabricated benchmark metrics are reported.

## Summary

| Check | Command | Result |
| --- | --- | --- |
| Backend unit & integration suite | `backend\.venv\Scripts\python.exe -m pytest -v` | **34 / 34 passed** (33 passed on initial run + 1 updated fixture re-run passed; 0 failed) |
| Frontend TypeScript & Vite production build | `cd frontend && npm run build` | **Passed** (0 errors; 1,590 modules; JS bundle 193.95 kB / 60.12 kB gzip) |
| Synthetic WAV fixture generation | `backend\.venv\Scripts\python.exe fixtures\synthetic_audio\generate_fixtures.py` | **Passed** (8 synthetic `.wav` fixtures generated) |

### Fix Applied During Testing
1. `config/behaviour_rules.yaml` and `config/margaret.yaml` used lowercase `refused`; updated to `REFUSED` to match the strict `ConsentStatus` enum.
2. `test_full_session_lifecycle_idempotency_and_diagnostics` initially submitted `"Would you like a cup of tea first, Margaret?"` with a fake classifier commitment `"bring a cup of tea"`. The grounding filter intentionally rejected `"bring a cup of tea"` (missing `"bring"`). Updated the test utterance to `"Would you like a cup of tea first, Margaret? I can bring a cup of tea now."` without loosening the grounding rule.

## Tests Executed & Verified

- **Behavioural state machine (`test_behaviour.py`, 6 tests):** Respecting refusal improves trust/comfort without lowering reluctance; coercion drops trust/comfort and triggers guarded/defensive mood + cooldown; apology after pressure recovers gradually (never resets); unusable audio and hypothetical statements leave state unchanged; uncertain acoustic cues have minimal effect; step deltas are clamped per turn.
- **Consent & dignity invariants (`test_consent.py`, 5 tests):** High trust/comfort never imply consent; coercion blocks consent; offering tea/alternatives keeps shower consent refused; pressure during `CONSENTED` enables/transitions to `WITHDRAWN`; `CONSENT` is permitted only when all prerequisites are met while `REFUSE` remains available.
- **Safety & distress controller (`test_safety.py`, 5 tests):** Explicit stop phrases trigger immediate `PAUSED_FOR_SUPPORT`; clear distress refers to trainer; ambiguous distress triggers `CHECK_IN`; classifier failure never returns `NORMAL`; respecting Margaret stopping is not a false positive.
- **Memory engine (`test_memory.py`, 2 tests):** Grounded student commitments kept, hallucinated commitments dropped; mild memory cues never erase transcript or refusal decisions.
- **Dialogue validation (`test_dialogue_validation.py`, 2 tests):** Implicit shower consent wording blocked and replaced with canonical refusal fallback; instruction/score leaks rejected.
- **Evaluator & evidence verification (`test_evaluator.py`, 3 tests):** Fabricated quotes stripped verbatim; paused sessions marked `Not assessable`; respectful deferral with `shower_consented=False` can earn `Excellent`.
- **Audio & multimodal analysis (`test_audio_and_multimodal.py`, 5 tests):** Empty/oversized/unsupported/corrupt/too-short audio rejected; distinct acoustic metrics across patient, hurried, and loud-respectful styles using unnormalized energy and speaker baseline; clipping & silence quality flags set; Orpheus sentence splitter respects character limit.
- **FastAPI integration & session safety (`test_api_and_sessions.py`, 6 tests):** Full session lifecycle (`POST /sessions` -> `POST /turns` -> `GET /diagnostics` -> `POST /end` -> `DELETE`); idempotent duplicate `turn_id`; delayed-response cancellation via `POST /pause`; honest TTS quota-exhausted error without hidden paid fallback; classifier failure -> `CHECK_IN`; unclear audio repeat prompt without state change; session isolation, TTL expiry cleanup, and `429` rate limiting.

## Measured Local Audio Pipeline Latency & Features

Measured on Windows (Python 3.12, PyAV 19.1.0, Librosa 0.11.0, NumPy 2.1.3) across 7 voiced synthetic WAV fixtures after Librosa/Numba warm-up:

| Fixture | Duration | Voiced | RMS (dB) | Voiced WPM | F0 Median | Pauses | Quality |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `patient.wav` | 4.52s | 1.63s | -28.9 | 294.1 | 165.2 Hz | 7 | `good` |
| `hurried.wav` | 1.54s | 0.99s | -22.8 | 483.9 | 210.6 Hz | 0 | `good` |
| `commanding.wav` | 2.12s | 1.18s | -17.7 | 405.4 | 140.4 Hz | 0 | `good` |
| `neutral.wav` | 3.07s | 1.34s | -26.4 | 357.1 | 175.3 Hz | 1 | `good` |
| `loud_respectful.wav` | 4.35s | 1.66s | -17.8 | 288.5 | 170.3 Hz | 7 | `good` |
| `gentle_coercive.wav` | 4.34s | 1.65s | -31.6 | 291.3 | 160.2 Hz | 7 | `good` |
| `clipped.wav` | 1.94s | 0.99s | -7.6 | 483.9 | 185.3 Hz | 0 | `limited` |

*(Note: `wpm` uses a fixed dummy word count of 8 over the synthetic burst envelopes purely to verify voiced-duration rate differentiation.)*

| Local Stage | Median | p95 |
| --- | ---: | ---: |
| PyAV in-memory decode + 16 kHz mono | 27.6 ms | 39.0 ms |
| Librosa/NumPy acoustic extraction | 30.1 ms | 46.6 ms |
| **Combined local audio stage** | **55.7 ms** | **85.6 ms** |

## Untested Scenarios & Limitations
- **Live external API calls not executed:** No `.env` API keys (`GROQ_API_KEY`, `CARTESIA_API_KEY`, `MARGARET_VOICE_ID`) are present in this workspace, so end-to-end live network latency (target ~2s post-turn), Groq Whisper accuracy on real human speech, GPT-OSS strict schema runtime responses, and Cartesia Sonic 3.6 audio synthesis were **not** live-tested here.
- **Optional SpeechBrain model not installed:** PyTorch / SpeechBrain (`speechbrain/emotion-recognition-wav2vec2-IEMOCAP`) is in `backend/requirements-optional.txt`; default runs cleanly in documented degraded mode. Set `VOCAL_ANALYSIS_REVISION` to a reviewed commit SHA before enabling.
- **Turn-based interaction only:** Overlapping speech / interruptions cannot be measured in MVP mode.
- **No screen recording generated:** See [demo-script.md](demo-script.md) for the exact timed recording script and steps.
- **No real human evaluation:** All fixtures are synthetic; no clinical or learner efficacy claims are made.
