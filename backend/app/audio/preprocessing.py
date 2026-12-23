"""In-memory audio validation and decoding (mono 16 kHz, preserving natural amplitude)."""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

import numpy as np

TARGET_SAMPLE_RATE = 16000

SUPPORTED_MIME_PREFIXES = (
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/mpeg",
    "audio/mp3",
    "audio/flac",
    "application/octet-stream",  # Validated further by container decode
)

SUPPORTED_EXTENSIONS = (".webm", ".ogg", ".wav", ".mp4", ".m4a", ".mp3", ".mpeg", ".flac")


class AudioValidationError(ValueError):
    """Raised when uploaded audio is empty, unsupported, malformed, or outside limits."""


@dataclass(frozen=True)
class DecodedAudio:
    """In-memory mono float32 waveform at 16 kHz without peak normalization."""

    waveform_16k: np.ndarray
    sample_rate: int
    duration_seconds: float
    original_sample_rate: int
    original_channels: int


def validate_upload_metadata(
    *,
    audio_bytes: bytes,
    filename: str,
    mime_type: str,
    max_bytes: int,
) -> str:
    """Validate raw uploaded audio payload size and declared type before decoding."""
    if not audio_bytes:
        raise AudioValidationError("Audio payload is empty.")
    if len(audio_bytes) > max_bytes:
        raise AudioValidationError(
            f"Audio exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB)."
        )

    mime_clean = (mime_type or "").split(";", 1)[0].strip().lower()
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in (filename or "") else ""

    mime_ok = any(mime_clean.startswith(p) for p in SUPPORTED_MIME_PREFIXES) if mime_clean else False
    ext_ok = ext in SUPPORTED_EXTENSIONS if ext else False

    if not mime_ok and not ext_ok:
        raise AudioValidationError(
            f"Unsupported audio format (mime='{mime_clean or 'unknown'}', ext='{ext or 'none'}')."
        )
    return mime_clean or _guess_mime_from_ext(ext)


def decode_audio_in_memory(
    audio_bytes: bytes,
    *,
    min_seconds: float = 0.25,
    max_seconds: float = 60.0,
) -> DecodedAudio:
    """Decode audio in memory to mono float32 at 16 kHz WITHOUT loudness normalization."""
    if not audio_bytes:
        raise AudioValidationError("Audio payload is empty.")

    samples: np.ndarray | None = None
    orig_sr = 0
    orig_ch = 0

    # Try PyAV first (handles webm/opus, ogg, mp4/aac, mp3, flac, wav in memory).
    try:
        samples, orig_sr, orig_ch = _decode_with_pyav(audio_bytes)
    except Exception:
        # Fallback for plain uncompressed PCM WAV if PyAV fails on a simple fixture.
        try:
            samples, orig_sr, orig_ch = _decode_pcm_wav(audio_bytes)
        except Exception as exc:
            raise AudioValidationError(
                "Could not decode audio payload. Please ensure your microphone recording is valid."
            ) from exc

    if samples is None or samples.size == 0 or orig_sr <= 0:
        raise AudioValidationError("Decoded audio contains no samples.")

    if not np.all(np.isfinite(samples)):
        raise AudioValidationError("Decoded audio contains invalid non-finite samples.")

    duration = float(samples.shape[0]) / float(orig_sr)
    if duration < min_seconds:
        raise AudioValidationError(
            f"Recording is too short ({duration:.2f}s). Please speak for at least {min_seconds:.2f} seconds."
        )
    if duration > max_seconds:
        raise AudioValidationError(
            f"Recording is too long ({duration:.1f}s). Maximum allowed duration is {max_seconds:.0f} seconds."
        )

    waveform_16k = _resample_if_needed(samples, orig_sr, TARGET_SAMPLE_RATE)
    # Keep natural amplitude scale (NO peak normalization) so relative loudness remains meaningful.
    waveform_16k = np.clip(waveform_16k.astype(np.float32, copy=False), -1.0, 1.0)

    return DecodedAudio(
        waveform_16k=waveform_16k,
        sample_rate=TARGET_SAMPLE_RATE,
        duration_seconds=round(float(waveform_16k.shape[0]) / TARGET_SAMPLE_RATE, 3),
        original_sample_rate=orig_sr,
        original_channels=orig_ch,
    )


def _decode_with_pyav(audio_bytes: bytes) -> tuple[np.ndarray, int, int]:
    import av  # Lazy import so unit tests remain snappy if unused

    buf = io.BytesIO(audio_bytes)
    with av.open(buf) as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise AudioValidationError("No audio stream found in upload.")
        stream = audio_streams[0]
        orig_sr = int(stream.codec_context.sample_rate or stream.rate or TARGET_SAMPLE_RATE)
        orig_ch = int(stream.codec_context.channels or 1)

        chunks: list[np.ndarray] = []
        resampler = av.audio.resampler.AudioResampler(format="fltp", layout="mono", rate=orig_sr)
        for frame in container.decode(stream):
            resampled_frames = resampler.resample(frame)
            if not isinstance(resampled_frames, list):
                resampled_frames = [resampled_frames]
            for rframe in resampled_frames:
                arr = rframe.to_ndarray()
                chunks.append(arr[0] if arr.ndim > 1 else arr)
        # Flush resampler
        flushed = resampler.resample(None)
        if flushed:
            if not isinstance(flushed, list):
                flushed = [flushed]
            for rframe in flushed:
                arr = rframe.to_ndarray()
                chunks.append(arr[0] if arr.ndim > 1 else arr)

        if not chunks:
            raise AudioValidationError("Decoded audio stream was empty.")
        mono = np.concatenate(chunks).astype(np.float32)
        return mono, orig_sr, orig_ch


def _decode_pcm_wav(audio_bytes: bytes) -> tuple[np.ndarray, int, int]:
    with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
        orig_ch = wf.getnchannels()
        sample_width = wf.getsampwidth()
        orig_sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sample_width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise AudioValidationError(f"Unsupported WAV sample width: {sample_width}")

    if orig_ch > 1:
        data = data.reshape(-1, orig_ch).mean(axis=1)
    return data.astype(np.float32), orig_sr, orig_ch


def _resample_if_needed(samples: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    if orig_sr == target_sr:
        return samples.astype(np.float32)
    try:
        import librosa

        return librosa.resample(samples.astype(np.float32), orig_sr=orig_sr, target_sr=target_sr)
    except Exception:
        # Linear interpolation fallback preserves amplitude without failing.
        ratio = target_sr / float(orig_sr)
        new_len = max(1, int(round(len(samples) * ratio)))
        x_old = np.linspace(0.0, 1.0, num=len(samples), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=new_len, endpoint=False)
        return np.interp(x_new, x_old, samples).astype(np.float32)


def _guess_mime_from_ext(ext: str) -> str:
    return {
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
        ".mp4": "audio/mp4",
        ".m4a": "audio/m4a",
        ".mp3": "audio/mpeg",
        ".mpeg": "audio/mpeg",
        ".flac": "audio/flac",
    }.get(ext, "audio/webm")
