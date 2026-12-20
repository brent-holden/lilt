"""Speech engines: turn a phrase of audio into text plus its language.

Both engines answer hear(samples) with what was said and the language it
was said in; hear(samples, language) takes the language as given. When the
detected language is a guess and the language heard last is a close
runner-up, the session asks for retry(samples, heard, language):
Whisper listens again forced to that language, Parakeet only relabels (its
transcript doesn't depend on the language).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from . import textlang
from .models import PARAKEET, ModelSpec

RATE = 16_000
MAX_COMPRESSION = 2.4  # Whisper's own threshold for repetitive hallucinations


@dataclass(frozen=True)
class Heard:
    text: str
    language: str  # "" when nothing pointed to a language
    probability: float = 1.0
    candidates: dict[str, float] = field(default_factory=dict)


class WhisperEngine:
    def __init__(self, model, translate: bool) -> None:
        self.model = model
        self.task = "translate" if translate else "transcribe"

    @classmethod
    def load(cls, path: Path, threads: int, translate: bool) -> WhisperEngine:
        from faster_whisper import WhisperModel

        model = WhisperModel(
            str(path),
            device="cpu",
            compute_type="int8",
            cpu_threads=threads,
            num_workers=1,
        )
        return cls(model, translate)

    def hear(self, samples: np.ndarray, language: str | None = None) -> Heard:
        segments, info = self.model.transcribe(
            samples,
            language=language,
            task=self.task,
            beam_size=1,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
        )
        kept = [
            seg.text.strip()
            for seg in segments
            if getattr(seg, "compression_ratio", 0.0) <= MAX_COMPRESSION
        ]
        text = " ".join(" ".join(kept).split())
        detected = getattr(info, "language", "") or language or ""
        if language:
            return Heard(text, detected)
        return Heard(
            text,
            detected,
            getattr(info, "language_probability", 1.0),
            dict(getattr(info, "all_language_probs", None) or []),
        )

    def retry(self, samples: np.ndarray, _heard: Heard, language: str) -> Heard:
        return self.hear(samples, language)


class ParakeetEngine:
    def __init__(self, model, hears: frozenset[str] | None) -> None:
        self.model = model
        self.hears = hears

    @classmethod
    def load(
        cls, path: Path, threads: int, hears: frozenset[str] | None
    ) -> ParakeetEngine:
        import onnx_asr
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        options.log_severity_level = 3  # errors only
        model = onnx_asr.load_model(
            "nemo-parakeet-tdt-0.6b-v3",
            str(path),
            quantization="int8",
            sess_options=options,
        )
        return cls(model, hears)

    def hear(self, samples: np.ndarray, language: str | None = None) -> Heard:
        text = self.model.recognize(samples, sample_rate=RATE)
        text = " ".join(str(text).split())
        if language:  # chosen by the user: nothing to detect
            return Heard(text, language)
        language, probability, candidates = textlang.detect(text, self.hears)
        return Heard(text, language, probability, candidates)

    def retry(self, _samples: np.ndarray, heard: Heard, language: str) -> Heard:
        return replace(heard, language=language, probability=1.0, candidates={})


def load(spec: ModelSpec, path: Path, threads: int, translate: bool):
    """The engine for a speech model, loaded and ready."""
    if spec.family == PARAKEET:
        return ParakeetEngine.load(path, threads, spec.hears)
    return WhisperEngine.load(path, threads, translate)
