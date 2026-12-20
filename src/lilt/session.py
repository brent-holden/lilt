"""Background speech recognition and translation.

Audio is cut into phrases at natural pauses. Each phrase takes one of two
routes:

- Into English with a speech model that can translate: Whisper's own
  translate task, a single pass.
- Anything else: the speech model transcribes in the language it hears, then
  the translation model translates that text into the target language. Speech
  that is already in the target language is shown as is.
"""

from __future__ import annotations

import os
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from gi.repository import GLib

from . import languages, models, speech
from .models import ModelSpec
from .speech import RATE

MIN_PHRASE = 2.5  # seconds: shortest phrase sent to Whisper
MAX_PHRASE = 8.0  # seconds: cut here even without a pause (music rarely pauses)
PAUSE = 0.35  # seconds of quiet that end a phrase
FRAME = 0.03  # seconds per loudness frame
SURE_LANGUAGE = 0.5  # below this, detection is a guess


def next_cut(samples: np.ndarray) -> int | None:
    """Where to end the next phrase in int16 `samples`, or None to wait.

    Prefers the end of the first pause after MIN_PHRASE seconds; at
    MAX_PHRASE without one, cuts at the quietest moment of the last third.
    """
    frame = int(RATE * FRAME)
    count = len(samples) // frame
    if count * frame < RATE * MIN_PHRASE:
        return None
    frames = samples[: count * frame].astype(np.float32).reshape(count, frame) / 32768.0
    loudness = np.sqrt(np.mean(np.square(frames), axis=1))
    quiet = loudness < max(0.003, 0.25 * float(np.percentile(loudness, 90)))
    need = max(1, round(PAUSE / FRAME))
    run = 0
    for i in range(round(MIN_PHRASE / FRAME), count):
        run = run + 1 if quiet[i] else 0
        if run >= need:
            return (i + 1) * frame
    if count * frame >= RATE * MAX_PHRASE:
        start = count * 2 // 3
        return (start + int(np.argmin(loudness[start:])) + 1) * frame
    return None


@dataclass(frozen=True)
class Phrase:
    text: str  # what to show: the translation (or the original, see below)
    language: str  # detected source language (Whisper code)
    original: str = ""  # recognised source text, when the route produced it
    untranslated: bool = False  # couldn't translate from this language


class TranscriptionSession:
    """Owns the models and processes audio away from the UI thread."""

    def __init__(
        self,
        speech: ModelSpec,
        target: str,
        translation: ModelSpec | None,
        on_ready: Callable[[TranscriptionSession], None],
        on_phrase: Callable[[TranscriptionSession, Phrase], None],
        on_error: Callable[[TranscriptionSession, str], None],
        source: str = languages.AUTO,
    ) -> None:
        self.speech = speech
        self.target = target
        self.source = source  # languages.AUTO, or the language always spoken
        self.translation = translation
        self.on_ready = on_ready
        self.on_phrase = on_phrase
        self.on_error = on_error
        self._last_language = ""  # last confidently detected language
        self.direct = target == "en" and speech.translates and source != target
        if not self.direct and translation is None and source != target:
            raise ValueError("a translation model is required for this target")
        self._audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=48)
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name=f"transcriber-{speech.id}", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def submit_audio(self, chunk: bytes) -> None:
        if self._stop_event.is_set():
            return
        try:
            self._audio_queue.put_nowait(chunk)
        except queue.Full:
            # Prefer recent audio over building up an ever-growing delay.
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._audio_queue.put_nowait(chunk)
            except queue.Full:
                pass

    def stop(self) -> None:
        self._stop_event.set()
        try:
            self._audio_queue.put_nowait(None)
        except queue.Full:
            pass

    def _error(self, message: str) -> None:
        if not self._stop_event.is_set():
            GLib.idle_add(self.on_error, self, message)

    def _run(self) -> None:
        cpus = os.cpu_count() or 4
        try:
            engine = speech.load(
                self.speech,
                models.model_path(self.speech),
                threads=max(1, min(8, cpus)),
                translate=self.direct,
            )
        except Exception as exc:  # noqa: BLE001 — report model failures to the UI.
            self._error(
                f"Could not load the {self.speech.label} speech model. {_first_line(exc)}"
            )
            return

        translator = None
        if not self.direct:
            try:
                from .translator import Translator

                translator = Translator(
                    self.translation,
                    models.model_path(self.translation),
                    threads=max(1, min(4, cpus // 2)),
                )
            except Exception as exc:  # noqa: BLE001
                self._error(
                    f"Could not load the {self.translation.label} translation model. "
                    f"{_first_line(exc)}"
                )
                return

        if self._stop_event.is_set():
            return
        GLib.idle_add(self.on_ready, self)

        pending = bytearray()
        while not self._stop_event.is_set():
            try:
                chunk = self._audio_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if chunk is None:
                break
            pending.extend(chunk)
            cut = next_cut(np.frombuffer(pending, dtype=np.int16))
            if cut is None:
                continue
            window = bytes(pending[: cut * 2])
            del pending[: cut * 2]
            try:
                phrase = self._process(engine, translator, window)
            except Exception as exc:  # noqa: BLE001 — report inference failures to the UI.
                self._error(f"Translation failed: {_first_line(exc)}")
                return
            if phrase is not None and not self._stop_event.is_set():
                GLib.idle_add(self.on_phrase, self, phrase)

    def _process(self, engine, translator, pcm: bytes) -> Phrase | None:
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if samples.size == 0:
            return None
        if float(np.sqrt(np.mean(np.square(samples)))) < 0.0015:
            return None  # silence

        if self.source != languages.AUTO:
            heard = engine.hear(samples, self.source)
        else:
            heard = self._hear_detecting(engine, samples)
        text, language = heard.text, heard.language
        if not text:
            return None

        if self.direct:
            return Phrase(text=text, language=language)
        if not language or language == self.target:
            # Nothing says which language this is (a bare "Okay"), or it's
            # already in the target language: show it as heard.
            return Phrase(text=text, language=language, original=text)

        from .translator import UnsupportedLanguage, supports

        if not supports(self.translation, language):
            return Phrase(
                text=text, language=language, original=text, untranslated=True
            )
        try:
            translated = translator.translate(text, language, self.target)
        except UnsupportedLanguage:
            return Phrase(
                text=text, language=language, original=text, untranslated=True
            )
        return Phrase(text=translated or text, language=language, original=text)

    def _hear_detecting(self, engine, samples: np.ndarray):
        heard = engine.hear(samples)
        previous = self._last_language
        if heard.probability > SURE_LANGUAGE:
            self._last_language = heard.language
        elif previous and (
            not heard.language
            or (
                previous != heard.language
                and heard.candidates.get(previous, 0.0) >= heard.probability / 2
            )
        ):
            # A guess, and the language heard last is a close runner-up: on
            # short phrases detection often picks a near neighbour (Latin for
            # Spanish, say). Retry in the previous language. A real switch to
            # a new language scores the previous one near zero, so it stays.
            heard = engine.retry(samples, heard, previous)
        return heard


def _first_line(exc: BaseException) -> str:
    lines = str(exc).strip().splitlines()
    return (lines[0] if lines else exc.__class__.__name__)[:400]
