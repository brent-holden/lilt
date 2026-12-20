"""Text translation with NLLB-200 or M2M-100 through CTranslate2."""

from __future__ import annotations

from pathlib import Path

from . import languages
from .models import M2M100, NLLB, ModelSpec


class UnsupportedLanguage(ValueError):
    pass


def language_token(family: str, code: str) -> str | None:
    """The model's token for a Whisper language code, or None."""
    lang = languages.language(code)
    if lang is None:
        return None
    if family == NLLB:
        return lang.nllb
    if family == M2M100:
        return f"__{lang.m2m}__" if lang.m2m else None
    return None


def supports(spec: ModelSpec, code: str) -> bool:
    return language_token(spec.family, code) is not None


class Translator:
    def __init__(self, spec: ModelSpec, path: Path, threads: int = 4) -> None:
        import ctranslate2
        import sentencepiece

        self.spec = spec
        self._translator = ctranslate2.Translator(
            str(path), device="cpu", compute_type="int8", intra_threads=threads
        )
        self._sp = sentencepiece.SentencePieceProcessor(
            model_file=str(path / "sentencepiece.bpe.model")
        )

    def translate(self, text: str, source: str, target: str) -> str:
        src_token = language_token(self.spec.family, source)
        tgt_token = language_token(self.spec.family, target)
        if src_token is None:
            raise UnsupportedLanguage(
                f"{self.spec.label} can't translate from {source}"
            )
        if tgt_token is None:
            raise UnsupportedLanguage(
                f"{self.spec.label} can't translate into {target}"
            )
        tokens = [src_token, *self._sp.encode(text, out_type=str), "</s>"]
        result = self._translator.translate_batch(
            [tokens],
            target_prefix=[[tgt_token]],
            beam_size=2,
            max_decoding_length=256,
        )
        pieces = result[0].hypotheses[0][1:]  # drop the target-language token
        return self._sp.decode(pieces).strip()
