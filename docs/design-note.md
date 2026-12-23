# One-Page Design Note — Margaret Adaptive AI Care Training Simulator

## Problem & Learning Objective
Healthcare students often struggle with reluctant personal-care conversations where time pressure can unintentionally lead to rushing or overriding resident autonomy. **Margaret** is a voice-based prototype simulating an 82-year-old fictional care-home resident with mild memory loss who initially declines a morning shower. Success is **not** persuading Margaret to shower; respecting her refusal or deferring care can earn excellent formative feedback.

## Architecture Decisions
A modular **cascaded turn-based voice pipeline** (FastAPI + React/TypeScript/Vite) was chosen over full-duplex streaming or multi-agent frameworks to maximize reliability, low cost, auditability, and safety within internship scope. Provider interfaces (`SpeechToTextProvider`, `TextToSpeechProvider`, `LanguageModelProvider`, `VocalAnalysisProvider`, `SessionStore`) decouple simulation rules from Groq (`whisper-large-v3-turbo`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b`) and Cartesia (`sonic-3.6`, with Groq `canopylabs/orpheus-v1-english` and optional local `Kokoro-82M` alternatives). All core state lives in an isolated, TTL-expiring in-memory store with no database or persistent audio storage.

## Multimodal Tone Detection
Rather than relying on text sentiment alone, each utterance combines three complementary layers:
1. **Local Acoustic Features (Librosa/NumPy)**: Voiced duration, RMS energy (unnormalized), F0 median/variability, pause rate, clipping, SNR, and voiced speech rate compared only to the speaker's own within-session baseline—never fixed norms that could penalize accents, disability, or loud voices.
2. **Optional Vocal Expression Classifier (SpeechBrain wav2vec2-IEMOCAP)**: Experimental auxiliary signal (`neu`, `ang`, `hap`, `sad`) cached once on CPU. Gracefully enters degraded mode when unavailable, slow, or given poor audio.
3. **Semantic Behaviour Classifier (GPT-OSS 20B)**: Evaluates observable behaviours (acknowledgement, choice, permission, refusal respect, pressure, privacy, commitments, distress cues) using strict JSON schemas and verbatim evidence quotes.

## Consent, Dignity & Safety Override
An independent **deterministic consent engine** enforces 10 invariants: trust/comfort never imply consent; accepting tea never implies shower consent; coercion never produces agreement; and withdrawal is always permitted. Margaret's dialogue LLM can only pick from permitted actions, and post-generation validation blocks implicit consent phrasing or instruction leaks with deterministic in-character fallbacks. A separate **layered safety controller** monitors manual pause buttons, explicit stop phrases, and ambiguous/clear distress signals; if the classifier fails, it pauses for a neutral check-in rather than assuming safety. Pause/stop cancels pending responses on both client (`AbortController`) and server (session version checks), directing learners calmly to their trainer without diagnosing distress.

## Privacy & Estimated Cost
No real resident or student data, no voice cloning, no persistent audio, and no body logging. API keys remain server-side; CORS and sliding-window rate limits restrict access. Third-party processing follows Groq/Cartesia account terms (note: Cartesia free-tier licensing restrictions apply if used commercially). Estimated non-authoritative unit-cost tracking is built into developer diagnostics; per-session cost for a short 6–10 turn training run on configured Groq/Cartesia unit rates is typically only a few cents USD, subject to live provider pricing and reasoning-token usage.

## Limitations & Next Steps
Turn-based mode cannot measure overlapping speech interruptions. SpeechBrain IEMOCAP is not trained for clinical care or student distress detection and is strictly auxiliary. Optional offline STT/TTS (Faster Whisper, Kokoro-82M) and streaming speech (e.g., Deepgram Flux / Pipecat) are documented extensions once pilot evaluations validate latency and user experience.
