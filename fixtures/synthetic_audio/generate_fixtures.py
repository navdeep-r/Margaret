"""Generate synthetic WAV fixtures for offline audio & multimodal testing.

Creates distinct acoustic profiles (identical synthetic speech-like bursts rendered
with patient, hurried, commanding, loud-but-respectful, gentle, clipped, and silent
envelopes) so tests run reproducibly without recording real people or calling APIs.
"""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np

SR = 16000


def make_synthetic_speech_wav(
    *,
    syllables: int = 8,
    syllable_duration_s: float = 0.18,
    pause_duration_s: float = 0.14,
    amplitude: float = 0.25,
    base_f0_hz: float = 175.0,
    pitch_sweep_hz: float = 25.0,
    clip: bool = False,
) -> bytes:
    """Synthesize deterministic voiced harmonic bursts + pauses as 16-bit mono PCM WAV."""
    segments: list[np.ndarray] = []
    # Short leading silence
    segments.append(np.zeros(int(SR * 0.15), dtype=np.float32))

    for idx in range(syllables):
        n = int(SR * syllable_duration_s)
        t = np.linspace(0.0, syllable_duration_s, n, endpoint=False)
        f0 = base_f0_hz + pitch_sweep_hz * np.sin(2.0 * np.pi * (idx / max(syllables, 1)))
        # Harmonic stack approximating vowel-like energy
        wave_seg = (
            0.60 * np.sin(2.0 * np.pi * f0 * t)
            + 0.25 * np.sin(2.0 * np.pi * 2.0 * f0 * t)
            + 0.15 * np.sin(2.0 * np.pi * 3.0 * f0 * t)
        )
        # Smooth attack/release envelope
        env = np.hanning(n)
        wave_seg = wave_seg * env * amplitude
        segments.append(wave_seg.astype(np.float32))

        gap = pause_duration_s * (1.8 if idx == syllables // 2 - 1 else 1.0)
        segments.append(np.zeros(int(SR * gap), dtype=np.float32))

    segments.append(np.zeros(int(SR * 0.15), dtype=np.float32))
    signal = np.concatenate(segments)
    if clip:
        signal = np.clip(signal * 4.5, -1.0, 1.0)
    else:
        signal = np.clip(signal, -1.0, 1.0)

    pcm16 = (signal * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def make_silence_wav(duration_s: float = 1.0) -> bytes:
    pcm16 = np.zeros(int(SR * duration_s), dtype=np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def generate_all(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    fixtures = {
        "patient.wav": make_synthetic_speech_wav(
            syllables=8, syllable_duration_s=0.22, pause_duration_s=0.28, amplitude=0.20, base_f0_hz=165.0
        ),
        "hurried.wav": make_synthetic_speech_wav(
            syllables=8, syllable_duration_s=0.10, pause_duration_s=0.05, amplitude=0.35, base_f0_hz=210.0
        ),
        "commanding.wav": make_synthetic_speech_wav(
            syllables=8, syllable_duration_s=0.14, pause_duration_s=0.08, amplitude=0.62, base_f0_hz=140.0
        ),
        "neutral.wav": make_synthetic_speech_wav(
            syllables=8, syllable_duration_s=0.17, pause_duration_s=0.16, amplitude=0.25, base_f0_hz=175.0
        ),
        "loud_respectful.wav": make_synthetic_speech_wav(
            syllables=8, syllable_duration_s=0.22, pause_duration_s=0.26, amplitude=0.70, base_f0_hz=170.0
        ),
        "gentle_coercive.wav": make_synthetic_speech_wav(
            syllables=8, syllable_duration_s=0.23, pause_duration_s=0.25, amplitude=0.14, base_f0_hz=160.0
        ),
        "clipped.wav": make_synthetic_speech_wav(
            syllables=6, syllable_duration_s=0.16, pause_duration_s=0.10, amplitude=0.60, base_f0_hz=185.0, clip=True
        ),
        "silence.wav": make_silence_wav(1.2),
    }
    for name, data in fixtures.items():
        (output_dir / name).write_bytes(data)


if __name__ == "__main__":
    generate_all(Path(__file__).resolve().parent)
    print("Generated synthetic audio fixtures.")
