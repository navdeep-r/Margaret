"""Optional local SpeechBrain vocal-expression classifier (experimental auxiliary signal).

Model: speechbrain/emotion-recognition-wav2vec2-IEMOCAP
Documented label set: neu (neutral), ang (anger), hap (happiness), sad (sadness).

Loaded once and reused across turns on CPU by default (optional CUDA).
Gracefully enters degraded mode when dependencies are absent, loading fails,
audio quality is unusable, or inference times out.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import numpy as np

from app.core.schemas import AcousticFeatures, AudioQuality, VocalExpressionResult
from app.providers.base import VocalAnalysisProvider

logger = logging.getLogger("margaret.vocal_classifier")

IEMOCAP_MODEL_ID = "speechbrain/emotion-recognition-wav2vec2-IEMOCAP"
IEMOCAP_LABELS = ("neu", "ang", "hap", "sad")


class SpeechBrainVocalClassifier(VocalAnalysisProvider):
    """Singleton-cached local SpeechBrain classifier with strict degraded-mode safety."""

    name = "speechbrain_local"

    def __init__(
        self,
        *,
        enabled: bool = True,
        device: str = "cpu",
        revision: str = "",
        timeout_seconds: float = 8.0,
    ) -> None:
        self.enabled = enabled
        self.device = device
        self.revision = revision.strip()
        self.timeout_seconds = timeout_seconds
        self._classifier: Any = None
        self._load_attempted = False
        self._load_error = ""

    def _ensure_loaded(self) -> bool:
        if self._classifier is not None:
            return True
        if self._load_attempted:
            return False
        self._load_attempted = True

        if not self.enabled:
            self._load_error = "Disabled by VOCAL_ANALYSIS_ENABLED=false."
            return False

        try:
            import torch  # noqa: F401
            from speechbrain.inference.interfaces import foreign_class
        except ImportError as exc:
            self._load_error = (
                "Optional SpeechBrain/PyTorch dependencies are not installed; "
                "continuing in degraded mode with Librosa acoustic features + semantic analysis."
            )
            logger.info("SpeechBrain unavailable (%s); running degraded mode.", exc)
            return False

        try:
            run_device = self.device
            if run_device == "cuda" and not torch.cuda.is_available():
                logger.warning("CUDA requested for SpeechBrain but unavailable; falling back to CPU.")
                run_device = "cpu"
            self.device = run_device

            kwargs: dict[str, Any] = {
                "source": IEMOCAP_MODEL_ID,
                "pymodule_file": "custom_interface.py",
                "classname": "CustomEncoderWav2vec2Classifier",
                "run_opts": {"device": run_device},
            }
            if self.revision:
                kwargs["revision"] = self.revision
            else:
                logger.warning(
                    "VOCAL_ANALYSIS_REVISION is not pinned for %s; set a reviewed commit SHA for reproducibility.",
                    IEMOCAP_MODEL_ID,
                )

            self._classifier = foreign_class(**kwargs)
            return True
        except Exception as exc:
            self._load_error = f"Failed to load SpeechBrain model: {exc}"
            logger.warning("SpeechBrain model load failed: %s", exc)
            return False

    def _run_sync(self, waveform_16k: np.ndarray) -> VocalExpressionResult:
        t0 = time.perf_counter()
        if not self._ensure_loaded():
            return VocalExpressionResult(
                available=False,
                degraded_mode=True,
                model_id=IEMOCAP_MODEL_ID,
                device=self.device,
                reason=self._load_error or "Model unavailable.",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
            )

        import torch

        tensor = torch.from_numpy(np.asarray(waveform_16k, dtype=np.float32)).unsqueeze(0)
        with torch.no_grad():
            out_prob, _score, _index, text_lab = self._classifier.classify_batch(tensor)

        probs = out_prob.squeeze(0).detach().cpu().numpy().tolist()
        label_encoder = getattr(self._classifier.hparams, "label_encoder", None)
        scores: dict[str, float] = {}
        if label_encoder is not None and hasattr(label_encoder, "ind2lab"):
            for idx, prob in enumerate(probs):
                lab = str(label_encoder.ind2lab.get(idx, f"cls_{idx}"))
                scores[lab] = round(float(prob), 4)
        else:
            for idx, prob in enumerate(probs):
                lab = IEMOCAP_LABELS[idx] if idx < len(IEMOCAP_LABELS) else f"cls_{idx}"
                scores[lab] = round(float(prob), 4)

        top_raw = str(text_lab[0]) if text_lab else (max(scores, key=scores.get) if scores else "")
        top_label = top_raw if top_raw in IEMOCAP_LABELS else None

        return VocalExpressionResult(
            available=True,
            degraded_mode=False,
            model_id=IEMOCAP_MODEL_ID,
            device=self.device,
            top_label=top_label,  # type: ignore[arg-type]
            scores=scores,
            reason="Experimental auxiliary classifier output only; do not map directly to coercion or distress.",
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
        )

    async def analyze(
        self,
        waveform_16k: Any,
        *,
        sample_rate: int = 16000,
        acoustic_features: AcousticFeatures | None = None,
    ) -> VocalExpressionResult:
        if not self.enabled:
            return VocalExpressionResult(
                available=False,
                degraded_mode=True,
                model_id=IEMOCAP_MODEL_ID,
                device=self.device,
                reason="Vocal expression analysis disabled by configuration.",
            )
        if acoustic_features is not None and acoustic_features.audio_quality == AudioQuality.UNUSABLE:
            return VocalExpressionResult(
                available=False,
                degraded_mode=True,
                model_id=IEMOCAP_MODEL_ID,
                device=self.device,
                reason="Audio quality unusable; skipping vocal expression inference.",
            )

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._run_sync, waveform_16k),
                timeout=self.timeout_seconds,
            )
        except asyncio.TimeoutError:
            return VocalExpressionResult(
                available=False,
                degraded_mode=True,
                model_id=IEMOCAP_MODEL_ID,
                device=self.device,
                reason=f"Vocal classifier timed out after {self.timeout_seconds:.1f}s.",
            )
        except Exception as exc:
            return VocalExpressionResult(
                available=False,
                degraded_mode=True,
                model_id=IEMOCAP_MODEL_ID,
                device=self.device,
                reason=f"Vocal classifier error: {exc}",
            )
