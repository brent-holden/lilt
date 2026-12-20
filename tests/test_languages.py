import re
import unittest

from lilt import languages, models
from lilt.translator import language_token, supports


class LanguageTests(unittest.TestCase):
    def test_table_is_consistent(self) -> None:
        self.assertEqual(len(languages.TARGETS), len(languages.LANGUAGES))
        nllb = [lang.nllb for lang in languages.TARGETS]
        self.assertEqual(len(nllb), len(set(nllb)))
        for lang in languages.TARGETS:
            self.assertRegex(lang.nllb, r"^[a-z]{3}_[A-Z][a-z]{3}$", lang.code)

    def test_common_languages_present(self) -> None:
        for code in ("en", "es", "ru", "fr", "de", "ja", "zh", "uk"):
            self.assertIn(code, languages.LANGUAGES)

    def test_display_names(self) -> None:
        self.assertEqual(languages.LANGUAGES["en"].display, "English")
        self.assertEqual(languages.LANGUAGES["ru"].display, "Русский (Russian)")
        self.assertEqual(languages.name("es"), "Spanish")
        self.assertEqual(languages.name("la"), "Latin")  # detect-only
        self.assertEqual(languages.name("xx"), "XX")

    def test_tokens_per_family(self) -> None:
        self.assertEqual(language_token(models.NLLB, "es"), "spa_Latn")
        self.assertEqual(language_token(models.M2M100, "es"), "__es__")
        self.assertEqual(
            language_token(models.M2M100, "jw"), "__jv__"
        )  # Whisper → M2M code
        self.assertIsNone(language_token(models.M2M100, "mi"))  # not in M2M-100
        self.assertIsNone(language_token(models.NLLB, "la"))  # not in the table at all
        self.assertTrue(supports(models.NLLB_600M, "mi"))
        self.assertFalse(supports(models.M2M100_418M, "mi"))

    def test_targets_are_sorted(self) -> None:
        names = [lang.english for lang in languages.TARGETS]
        self.assertEqual(names, sorted(names))
        self.assertTrue(
            all(re.match(r"^[a-z]{2,3}$", lang.code) for lang in languages.TARGETS)
        )


if __name__ == "__main__":
    unittest.main()
