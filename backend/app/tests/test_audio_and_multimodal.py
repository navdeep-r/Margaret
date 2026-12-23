"""Tests for audio validation, in-memory decoding, acoustic cues, and Orpheus splitting."""

import pytest

from app.audio.acoustic_features import extract_acoustic_features
from app.audio.preprocessing import (
    AudioValidationError,
    decode_audio_in_memory,
    validate_upload_metadata,
)
from app.core.schemas import AudioQuality, SessionVocalBaseline
from app.providers.groq_tts import split_for_orpheus
from app.tests.helpers import make_test_wav


def test_audio_validation_rejects_empty_oversized_and_unsupported():
    with pytest.raises(AudioValidationError):
        validate_upload_metadata(audio_bytes=b"", filename="a.wav", mime_type="audio/wav", max_bytes=1024)
    with pytest.raises(AudioValidationError):
        validate_upload_metadata(audio_bytes=b"x" * 2048, filename="a.wav", mime_type="audio/wav", max_bytes=1024)
    with pytest.raises(AudioValidationError):
        validate_upload_metadata(audio_bytes=b"hello", filename="note.txt", mime_type="text/plain", max_bytes=1024)


def test_decode_rejects_corrupt_and_too_short_audio():
    with pytest.raises(AudioValidationError):
        decode_audio_in_memory(b"not valid audio data")

    tiny_wav = make_test_wav(syllables=1, syllable_s=0.05, pause_s=0.02)
    with pytest.raises(AudioValidationError):
        decode_audio_in_memory(tiny_wav, min_seconds=0.5)


def test_multimodal_acoustic_features_distinguish_delivery_styles():
    # Identical synthetic syllable count (same words), different speaking styles
    patient_wav = decode_audio_in_memory(
        make_test_wav(syllables=8, syllable_s=0.22, pause_s=0.28, amplitude=0.18, f0_hz=165.0)
    )
    hurried_wav = decode_audio_in_memory(
        make_test_wav(syllables=8, syllable_s=0.10, pause_s=0.05, amplitude=0.32, f0_hz=210.0)
    )
    loud_respectful_wav = decode_audio_in_memory(
        make_test_wav(syllables=8, syllable_s=0.22, pause_s=0.26, amplitude=0.68, f0_hz=170.0)
    )

    f_patient = extract_acoustic_features(patient_wav.waveform_16k, transcript_word_count=8)
    baseline = SessionVocalBaseline()
    baseline.update(f_patient.rms_energy, f_patient.f0_median_hz, f_patient.speech_rate_wpm)

    f_hurried = extract_acoustic_features(
        hurried_wav.waveform_16k, transcript_word_count=8, baseline=baseline
    )
    f_loud = extract_acoustic_features(
        loud_respectful_wav.waveform_16k, transcript_word_count=8, baseline=baseline
    )

    assert f_hurried.speech_rate_wpm > f_patient.speech_rate_wpm
    assert f_hurried.relative_speech_rate_ratio is not None and f_hurried.relative_speech_rate_ratio > 1.4
    assert f_loud.rms_energy > f_patient.rms_energy * 2.5
    assert f_loud.relative_loudness_z is not None and f_loud.relative_loudness_z > 1.0
    assert f_patient.pause_count > f_hurried.pause_count


def test_clipped_and_silent_audio_quality_flags():
    clipped = decode_audio_in_memory(make_test_wav(syllables=6, amplitude=0.7, clip=True))
    fc = extract_acoustic_features(clipped.waveform_16k)
    assert fc.is_clipped is True
    assert fc.audio_quality == AudioQuality.LIMITED

    import numpy as np

    silent = np.zeros(16000, dtype=np.float32)
    fs = extract_acoustic_features(silent)
    assert fs.audio_quality == AudioQuality.UNUSABLE


def test_orpheus_text_splitter_respects_char_limit():
    long_text = (
        "Thank you for being so patient with me this morning. "
        "I really appreciate you asking first and making sure the bathroom will be warm. "
        "Could we have a quiet cup of tea first and then decide?"
    )
    parts = split_for_orpheus(long_text, max_chars=120)
    assert len(parts) >= 2
    assert all(len(p) <= 120 for p in parts)
