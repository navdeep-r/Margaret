"""Local acoustic feature extraction using Librosa and NumPy.

Extracts speaker-relative cues without universal 'respectful voice' assumptions.
"""

from __future__ import annotations

import math

import numpy as np

from app.core.schemas import AcousticFeatures, AudioQuality, SessionVocalBaseline


def extract_acoustic_features(
    waveform_16k: np.ndarray,
    *,
    sample_rate: int = 16000,
    transcript_word_count: int | None = None,
    baseline: SessionVocalBaseline | None = None,
) -> AcousticFeatures:
    """Compute acoustic energy, voicing, pauses, pitch, speech rate, and quality indicators."""
    y = np.asarray(waveform_16k, dtype=np.float32)
    duration = float(len(y)) / float(sample_rate) if sample_rate > 0 else 0.0
    if y.size == 0 or duration <= 0:
        return AcousticFeatures(
            audio_quality=AudioQuality.UNUSABLE,
            quality_notes=["Empty waveform."],
        )

    # Clipping indicator measured on unnormalized signal.
    clipping_ratio = float(np.mean(np.abs(y) >= 0.985))
    is_clipped = clipping_ratio >= 0.01

    frame_length = 1024
    hop_length = 256
    frame_duration = hop_length / float(sample_rate)

    rms_frames = _compute_rms_frames(y, frame_length=frame_length, hop_length=hop_length)
    rms_energy = float(np.sqrt(np.mean(np.square(y))))
    rms_db = float(20.0 * math.log10(max(rms_energy, 1e-6)))

    # Noise floor & voiced/silent segmentation using adaptive per-clip threshold.
    noise_floor = float(np.percentile(rms_frames, 15)) if rms_frames.size else 0.0
    peak_rms = float(np.max(rms_frames)) if rms_frames.size else 0.0
    snr_db: float | None = None
    if peak_rms > 1e-6:
        snr_db = round(float(20.0 * math.log10(peak_rms / max(noise_floor, 1e-6))), 1)

    activity_threshold = max(0.008, noise_floor * 2.2, peak_rms * 0.12)
    is_voiced = rms_frames >= activity_threshold

    voiced_frames = int(np.sum(is_voiced))
    voiced_duration = min(duration, voiced_frames * frame_duration)
    silence_duration = max(0.0, duration - voiced_duration)
    silence_ratio = silence_duration / duration if duration > 0 else 1.0

    pause_count = _count_pauses(is_voiced, frame_duration=frame_duration, min_pause_seconds=0.22)
    pause_rate = (pause_count / (duration / 60.0)) if duration > 0 else 0.0

    # Fundamental frequency (F0) estimate where measurable.
    f0_median, f0_std, pitch_var_st = _estimate_pitch(y, sample_rate=sample_rate)

    # Speech rate uses VOICED duration (not total clip with leading/trailing silence).
    speech_rate_wpm: float | None = None
    if transcript_word_count is not None and transcript_word_count > 0 and voiced_duration >= 0.3:
        speech_rate_wpm = round(transcript_word_count / (voiced_duration / 60.0), 1)

    # Compare to temporary within-session baseline ONLY (never universal speaker norms).
    rel_loudness_z: float | None = None
    rel_pitch_ratio: float | None = None
    rel_rate_ratio: float | None = None
    if baseline is not None and baseline.sample_count >= 1:
        if len(baseline.rms_values) >= 1:
            mean_rms = float(np.mean(baseline.rms_values))
            std_rms = float(np.std(baseline.rms_values)) if len(baseline.rms_values) >= 2 else max(mean_rms * 0.25, 1e-4)
            if std_rms > 1e-6:
                rel_loudness_z = round((rms_energy - mean_rms) / std_rms, 2)
        if f0_median is not None and baseline.f0_values:
            base_f0 = float(np.median(baseline.f0_values))
            if base_f0 > 0:
                rel_pitch_ratio = round(f0_median / base_f0, 2)
        if speech_rate_wpm is not None and baseline.wpm_values:
            base_wpm = float(np.median(baseline.wpm_values))
            if base_wpm > 0:
                rel_rate_ratio = round(speech_rate_wpm / base_wpm, 2)

    quality_notes: list[str] = []
    if rms_energy < 0.004 or voiced_duration < 0.15:
        quality = AudioQuality.UNUSABLE
        quality_notes.append("Signal too quiet or insufficient voiced speech detected.")
    elif is_clipped:
        quality = AudioQuality.LIMITED
        quality_notes.append(f"Clipping detected on {clipping_ratio * 100:.1f}% of samples.")
    elif snr_db is not None and snr_db < 8.0:
        quality = AudioQuality.LIMITED
        quality_notes.append(f"Low estimated signal-to-noise ratio ({snr_db:.1f} dB).")
    elif duration < 0.6:
        quality = AudioQuality.LIMITED
        quality_notes.append("Very short utterance limits acoustic reliability.")
    else:
        quality = AudioQuality.GOOD

    return AcousticFeatures(
        duration_seconds=round(duration, 3),
        voiced_duration_seconds=round(voiced_duration, 3),
        silence_duration_seconds=round(silence_duration, 3),
        silence_ratio=round(silence_ratio, 3),
        pause_count=pause_count,
        pause_rate_per_minute=round(pause_rate, 1),
        rms_energy=round(rms_energy, 5),
        rms_db=round(rms_db, 1),
        relative_loudness_z=rel_loudness_z,
        f0_median_hz=round(f0_median, 1) if f0_median is not None else None,
        f0_std_hz=round(f0_std, 1) if f0_std is not None else None,
        pitch_variability_st=round(pitch_var_st, 2) if pitch_var_st is not None else None,
        relative_pitch_ratio=rel_pitch_ratio,
        speech_rate_wpm=speech_rate_wpm,
        relative_speech_rate_ratio=rel_rate_ratio,
        clipping_ratio=round(clipping_ratio, 4),
        is_clipped=is_clipped,
        snr_estimate_db=snr_db,
        audio_quality=quality,
        quality_notes=quality_notes,
    )


def summarize_acoustic_for_classifier(features: AcousticFeatures) -> dict[str, object]:
    """Compact non-judgmental summary passed to the semantic behaviour classifier."""
    return {
        "duration_s": features.duration_seconds,
        "voiced_duration_s": features.voiced_duration_seconds,
        "silence_ratio": features.silence_ratio,
        "pause_count": features.pause_count,
        "rms_db": features.rms_db,
        "relative_loudness_z_vs_session_baseline": features.relative_loudness_z,
        "f0_median_hz": features.f0_median_hz,
        "pitch_variability_semitones": features.pitch_variability_st,
        "relative_pitch_ratio_vs_session_baseline": features.relative_pitch_ratio,
        "speech_rate_wpm_voiced": features.speech_rate_wpm,
        "relative_speech_rate_ratio_vs_session_baseline": features.relative_speech_rate_ratio,
        "is_clipped": features.is_clipped,
        "audio_quality": features.audio_quality.value,
        "note": (
            "Relative metrics compare the speaker only to their own earlier turns in this session. "
            "Treat as uncertain supporting cues, never proof of disrespect or distress."
        ),
    }


def _compute_rms_frames(y: np.ndarray, *, frame_length: int, hop_length: int) -> np.ndarray:
    try:
        import librosa

        return librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length, center=True)[0]
    except Exception:
        # Pure NumPy fallback
        if len(y) < frame_length:
            pad = np.pad(y, (0, frame_length - len(y)))
            return np.array([float(np.sqrt(np.mean(np.square(pad))))], dtype=np.float32)
        frames = [
            float(np.sqrt(np.mean(np.square(y[i : i + frame_length]))))
            for i in range(0, len(y) - frame_length + 1, hop_length)
        ]
        return np.asarray(frames, dtype=np.float32)


def _count_pauses(is_voiced: np.ndarray, *, frame_duration: float, min_pause_seconds: float) -> int:
    if is_voiced.size == 0:
        return 0
    # Trim leading/trailing silence so only internal pauses count.
    voiced_indices = np.flatnonzero(is_voiced)
    if voiced_indices.size == 0:
        return 0
    interior = is_voiced[voiced_indices[0] : voiced_indices[-1] + 1]
    min_frames = max(1, int(round(min_pause_seconds / frame_duration)))
    pauses = 0
    run = 0
    for v in interior:
        if not v:
            run += 1
        else:
            if run >= min_frames:
                pauses += 1
            run = 0
    return pauses


def _estimate_pitch(y: np.ndarray, *, sample_rate: int) -> tuple[float | None, float | None, float | None]:
    if len(y) < int(sample_rate * 0.15):
        return None, None, None
    try:
        import librosa

        f0 = librosa.yin(y, fmin=65, fmax=420, sr=sample_rate, frame_length=1024, hop_length=256)
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256, center=True)[0]
        n = min(len(f0), len(rms))
        f0 = f0[:n]
        rms = rms[:n]
        thresh = max(0.01, float(np.percentile(rms, 35)))
        valid = f0[(rms >= thresh) & np.isfinite(f0) & (f0 >= 70) & (f0 <= 400)]
        if valid.size < 3:
            return None, None, None
        median_hz = float(np.median(valid))
        std_hz = float(np.std(valid))
        semitones = 12.0 * np.log2(valid / max(median_hz, 1.0))
        return median_hz, std_hz, float(np.std(semitones))
    except Exception:
        return None, None, None
