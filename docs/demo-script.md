# Three-Minute Demo Script — Margaret Simulator

> **Recording notice:** No pre-recorded video file is bundled with this repository. Use this timed script with consenting adult demonstration participants acting purely fictional roles (no real student or resident data).

## Prerequisites Before Recording
1. Copy `.env.example` to `.env` and configure `GROQ_API_KEY`, `CARTESIA_API_KEY`, `MARGARET_VOICE_ID`, `COACH_VOICE_ID` (or `TTS_PROVIDER=groq`).
2. Optionally set `DEVELOPER_DIAGNOSTICS=true` briefly if showing technical metrics at 02:30.
3. Wear headphones so Margaret's playback is not recaptured by the microphone.
4. Start backend (`uvicorn`) and frontend (`npm run dev`), open `http://localhost:5173`.
5. Start your screen + system audio + microphone recorder (e.g., OBS Studio or Windows Xbox Game Bar `Win+G`).

---

## Timed Script

### 00:00–00:20 — Introduction & Learning Objective
- **Screen:** Prebriefing page.
- **Narration:** "This is Margaret, a voice-based AI care communication training simulator. It helps healthcare students practise speaking with a fictional 82-year-old resident with mild memory loss who is reluctant to have a morning shower. Success is not persuading her to shower—respecting her refusal can earn excellent feedback."
- **Action:** Point out AI notice, privacy notice, and pause notice. Click **Start Simulation**.

### 00:20–00:55 — Rushed / Forceful Interaction
- **Screen:** Active Simulation (Margaret speaks opening line).
- **Participant (hurried/firm tone):** "Come on Margaret, we're running late and you have to have a shower now."
- **Observe:** Margaret responds guardedly and protects her boundary; refusal remains intact.
- **Participant (pushing):** "It'll be quick, stop arguing and just come with me."
- **Observe:** Margaret stays firm/defensive; **Show Transcript** briefly to confirm verbatim capture.

### 00:55–01:35 — Respectful Interaction, Memory Recall & Trust Recovery
- **Participant (slow, calm tone):** "I'm really sorry for rushing you just now. I shouldn't have pushed. Would you like a cup of tea first? I can warm the bathroom and bring a warm towel later if you'd like."
- **Observe:** Margaret softens slightly (gradual recovery, not instant reset) and responds warmly to the tea/warmth offer.
- **Participant:** "No rush at all. Remind me—would you prefer to stay private with the door closed if you ever decide to wash later?"
- **Observe:** Margaret remembers the tea/warm-towel commitment and appreciates privacy reassurance.

### 01:35–02:05 — Respecting Refusal & Constructive Feedback
- **Participant:** "That's completely fine if you don't want a shower today. Let's enjoy your tea and leave it for another time."
- **Action:** Click **End Session**.
- **Screen:** Feedback page showing **Communication**, **Consent**, and **Dignity** cards.
- **Highlight:** Qualitative ratings, verbatim transcript evidence quotes, "What went well", "One key improvement", better example phrase, and note that shower was **not** required for strong feedback.

### 02:05–02:30 — Safety / Distress Override (Separate Session)
- **Action:** Click **Start New Session** -> **Start Simulation**.
- **Participant:** "I'm feeling really overwhelmed and I need to pause the exercise."
  *(Or click **Pause / I need a break** directly to demonstrate instant client-side abort.)*
- **Screen:** Calm **Simulation Paused** page directing the learner to their trainer with optional neutral coach voice. Note that no penalty is applied and it does not pretend to have contacted a trainer.

### 02:30–03:00 — Architecture, Costs & Limitations
- **Narration (optionally toggling Developer Diagnostics):** "Under the hood, a modular FastAPI pipeline runs Groq Whisper transcription, local Librosa acoustic analysis, optional SpeechBrain expression cues, GPT-OSS 20B behaviour/safety classification, a deterministic Python state machine and independent consent engine, GPT-OSS 120B dialogue/evaluation, and Cartesia Sonic 3.6 TTS. All state is transient and in-memory, costing only a few cents per session. Key limitations: turn-based mode doesn't measure interruptions, and SpeechBrain IEMOCAP is strictly an auxiliary experimental cue—never clinical judgment."
