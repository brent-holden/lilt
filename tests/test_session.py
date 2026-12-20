"""The session's routing: Whisper-direct vs. transcribe-then-translate."""

import unittest
from types import SimpleNamespace

import numpy as np

from lilt import models
from lilt.session import RATE, TranscriptionSession, next_cut
from lilt.speech import ParakeetEngine, WhisperEngine

LOUD = (np.full(16_000 * 6, 8_000, dtype=np.int16)).tobytes()
SILENT = bytes(16_000 * 6 * 2)


class FakeWhisper:
    def __init__(
        self, text: str, language: str, probability: float = 0.9, others=None
    ) -> None:
        self.text, self.language, self.probability = text, language, probability
        self.others = others or {}
        self.compression = 1.2
        self.tasks = []
        self.forced = []

    def transcribe(self, _samples, task, language=None, **_kwargs):
        self.tasks.append(task)
        self.forced.append(language)
        segment = SimpleNamespace(
            text=f" {self.text} ", compression_ratio=self.compression
        )
        info = SimpleNamespace(
            language=language or self.language,
            language_probability=self.probability,
            all_language_probs=[
                (self.language, self.probability),
                *self.others.items(),
            ],
        )
        return [segment], info


class FakeTranslator:
    def __init__(self) -> None:
        self.calls = []

    def translate(self, text, source, target):
        self.calls.append((text, source, target))
        return f"<{target}>{text}"


class FakeParakeet:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def recognize(self, _samples, sample_rate):
        assert sample_rate == RATE
        self.calls += 1
        return self.text


def engine(s: TranscriptionSession, fake):
    if isinstance(fake, FakeParakeet):
        return ParakeetEngine(fake, s.speech.hears)
    return WhisperEngine(fake, translate=s.direct)


def session(speech, target, translation=None, source="auto") -> TranscriptionSession:
    noop = lambda *_: None
    return TranscriptionSession(
        speech, target, translation, noop, noop, noop, source=source
    )


def tone(seconds: float, level: int = 8_000) -> np.ndarray:
    return np.full(int(RATE * seconds), level, dtype=np.int16)


def quiet(seconds: float) -> np.ndarray:
    return np.zeros(int(RATE * seconds), dtype=np.int16)


class PhrasingTests(unittest.TestCase):
    def test_waits_for_minimum_length(self) -> None:
        self.assertIsNone(next_cut(np.concatenate([tone(1.0), quiet(1.0)])))

    def test_cuts_at_first_pause_after_minimum(self) -> None:
        samples = np.concatenate([tone(3.0), quiet(0.6), tone(2.0)])
        cut = next_cut(samples)
        self.assertIsNotNone(cut)
        self.assertTrue(RATE * 3.0 < cut <= RATE * 3.6, cut / RATE)

    def test_waits_while_speech_continues(self) -> None:
        self.assertIsNone(next_cut(tone(5.0)))

    def test_cuts_at_maximum_without_pause(self) -> None:
        samples = np.concatenate([tone(6.0), tone(0.1, 2_000), tone(2.5)])
        cut = next_cut(samples)
        self.assertIsNotNone(cut)
        self.assertTrue(RATE * 6.0 <= cut <= RATE * 6.2, cut / RATE)


class RoutingTests(unittest.TestCase):
    def test_english_with_translating_model_uses_whisper_directly(self) -> None:
        s = session(models.WHISPER_SMALL, "en")
        whisper = FakeWhisper("Hello", "es")
        phrase = s._process(engine(s, whisper), None, LOUD)
        self.assertEqual(whisper.tasks, ["translate"])
        self.assertEqual((phrase.text, phrase.language), ("Hello", "es"))

    def test_other_targets_transcribe_then_translate(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.NLLB_600M)
        whisper, mt = FakeWhisper("Привет", "ru"), FakeTranslator()
        phrase = s._process(engine(s, whisper), mt, LOUD)
        self.assertEqual(whisper.tasks, ["transcribe"])
        self.assertEqual(mt.calls, [("Привет", "ru", "fr")])
        self.assertEqual(phrase.text, "<fr>Привет")
        self.assertEqual(phrase.original, "Привет")

    def test_turbo_translates_to_english_through_mt(self) -> None:
        s = session(models.WHISPER_TURBO, "en", models.NLLB_600M)
        whisper, mt = FakeWhisper("Hola", "es"), FakeTranslator()
        self.assertEqual(s._process(engine(s, whisper), mt, LOUD).text, "<en>Hola")
        self.assertEqual(whisper.tasks, ["transcribe"])

    def test_speech_already_in_target_is_shown_as_is(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        phrase = s._process(engine(s, FakeWhisper("Bonjour", "fr")), mt, LOUD)
        self.assertEqual(phrase.text, "Bonjour")
        self.assertEqual(mt.calls, [])

    def test_unsupported_source_is_flagged(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.M2M100_418M)
        phrase = s._process(
            engine(s, FakeWhisper("Kia ora", "mi")), FakeTranslator(), LOUD
        )
        self.assertTrue(phrase.untranslated)
        self.assertEqual(phrase.text, "Kia ora")

    def test_repetitive_hallucination_is_dropped(self) -> None:
        s = session(models.WHISPER_SMALL, "en")
        whisper = FakeWhisper("ლლლლლლლლლლლლ", "la")
        whisper.compression = 9.0
        self.assertIsNone(s._process(engine(s, whisper), None, LOUD))

    def test_unsure_guess_with_previous_runner_up_retries_it(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        s._process(engine(s, FakeWhisper("Привет", "ru", 0.95)), mt, LOUD)
        guess = FakeWhisper("Как дела", "la", 0.3, {"ru": 0.25})
        phrase = s._process(engine(s, guess), mt, LOUD)
        self.assertEqual(guess.forced, [None, "ru"])
        self.assertEqual(phrase.language, "ru")
        self.assertEqual(mt.calls[-1], ("Как дела", "ru", "fr"))

    def test_unsure_real_switch_is_not_overridden(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        s._process(engine(s, FakeWhisper("Hola", "es", 0.9)), mt, LOUD)
        russian = FakeWhisper("Привет", "ru", 0.17, {"la": 0.17, "es": 0.0})
        self.assertEqual(s._process(engine(s, russian), mt, LOUD).language, "ru")
        self.assertEqual(russian.forced, [None])

    def test_confident_language_change_is_followed(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        s._process(engine(s, FakeWhisper("Привет", "ru", 0.95)), mt, LOUD)
        spanish = FakeWhisper("Hola", "es", 0.9)
        self.assertEqual(s._process(engine(s, spanish), mt, LOUD).language, "es")
        self.assertEqual(spanish.forced, [None])

    def test_parakeet_always_translates_through_mt(self) -> None:
        s = session(models.PARAKEET_V3, "en", models.NLLB_600M)
        mt = FakeTranslator()
        phrase = s._process(
            engine(
                s, FakeParakeet("Me encanta esta canción, pero no entiendo la letra.")
            ),
            mt,
            LOUD,
        )
        self.assertEqual(phrase.language, "es")
        self.assertEqual(mt.calls[0][1:], ("es", "en"))

    def test_parakeet_language_comes_from_the_transcript(self) -> None:
        s = session(models.PARAKEET_V3, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        heard = engine(
            s, FakeParakeet("Мені дуже подобається ця пісня, але я не розумію слів.")
        )
        self.assertEqual(s._process(heard, mt, LOUD).language, "uk")

    def test_parakeet_unclear_phrase_keeps_previous_language(self) -> None:
        s = session(models.PARAKEET_V3, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        s._process(engine(s, FakeParakeet("Мне очень нравится эта песня.")), mt, LOUD)
        fake = FakeParakeet("Привет, как дела?")  # Russian or Bulgarian: a tie
        phrase = s._process(engine(s, fake), mt, LOUD)
        self.assertEqual(phrase.language, "ru")
        self.assertEqual(fake.calls, 1)  # relabelled, not recognised twice

    def test_parakeet_phrase_without_any_language_is_shown_as_is(self) -> None:
        s = session(models.PARAKEET_V3, "fr", models.NLLB_600M)
        mt = FakeTranslator()
        phrase = s._process(engine(s, FakeParakeet("Okay.")), mt, LOUD)
        self.assertEqual((phrase.text, phrase.untranslated), ("Okay.", False))
        self.assertEqual(mt.calls, [])

    def test_parakeet_needs_translation_model_even_for_english(self) -> None:
        with self.assertRaises(ValueError):
            session(models.PARAKEET_V3, "en")

    def test_chosen_source_is_forced_on_whisper(self) -> None:
        s = session(models.WHISPER_SMALL, "fr", models.NLLB_600M, source="es")
        mt = FakeTranslator()
        whisper = FakeWhisper("Hola", "la", 0.2, {"es": 0.15})
        phrase = s._process(engine(s, whisper), mt, LOUD)
        self.assertEqual(whisper.forced, ["es"])  # one pass, no detection
        self.assertEqual(mt.calls, [("Hola", "es", "fr")])
        self.assertEqual(phrase.language, "es")

    def test_chosen_source_into_english_still_uses_whisper_translate(self) -> None:
        s = session(models.WHISPER_SMALL, "en", source="ru")
        whisper = FakeWhisper("Hello", "ru")
        s._process(engine(s, whisper), None, LOUD)
        self.assertEqual((whisper.tasks, whisper.forced), (["translate"], ["ru"]))

    def test_chosen_source_overrides_parakeet_detection(self) -> None:
        s = session(models.PARAKEET_V3, "en", models.NLLB_600M, source="bg")
        mt = FakeTranslator()
        phrase = s._process(engine(s, FakeParakeet("Привет, как дела?")), mt, LOUD)
        self.assertEqual(phrase.language, "bg")
        self.assertEqual(mt.calls[0][1], "bg")

    def test_source_same_as_target_only_transcribes(self) -> None:
        s = session(models.WHISPER_SMALL, "en", source="en")  # no MT needed
        whisper = FakeWhisper("Hello there", "en")
        phrase = s._process(engine(s, whisper), None, LOUD)
        self.assertEqual(whisper.tasks, ["transcribe"])
        self.assertEqual(phrase.text, "Hello there")

    def test_silence_is_skipped(self) -> None:
        s = session(models.WHISPER_SMALL, "en")
        self.assertIsNone(s._process(engine(s, FakeWhisper("x", "en")), None, SILENT))

    def test_translation_model_required_when_needed(self) -> None:
        with self.assertRaises(ValueError):
            session(models.WHISPER_SMALL, "de")


if __name__ == "__main__":
    unittest.main()
