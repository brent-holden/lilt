"""GUI smoke test: build the window off-screen and exercise its state changes.

Run with:  PYTHONPATH=src python3 -m unittest tests.test_gui_smoke
(needs a display; CI uses Xvfb)
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib

from lilt import APP_ID, languages, models
from lilt.preferences import PreferencesDialog
from lilt.session import Phrase
from lilt.settings import SettingsStore
from lilt.window import IDLE, TranslatorWindow


def spin(seconds: float) -> None:
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


class WindowSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Adw.init()
        cls.app = Adw.Application(application_id=f"{APP_ID}.Test")
        cls.app.register(None)

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        # Empty models dir and a mirror with nothing in it: downloads fail fast.
        self.env = patch.dict(
            os.environ,
            {
                "LILT_MODELS_DIR": str(root / "models"),
                "LILT_MODEL_MIRROR": (root / "x").as_uri(),
            },
        )
        self.env.start()
        self.store = SettingsStore(root / "settings.ini")
        self.window = TranslatorWindow(self.app, store=self.store)

    def tearDown(self) -> None:
        self.window.destroy()
        self.env.stop()
        self.tmp.cleanup()

    def text(self) -> str:
        buf = self.window.buffer
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def select_source(self, code: str) -> None:
        if code == languages.AUTO:
            self.window.from_dropdown.set_selected(0)
            return
        codes = [lang.code for lang in languages.TARGETS]
        self.window.from_dropdown.set_selected(codes.index(code) + 1)

    def select_target(self, code: str) -> None:
        codes = [lang.code for lang in languages.TARGETS]
        self.window.target_dropdown.set_selected(codes.index(code))

    def test_starts_on_empty_page(self) -> None:
        self.assertEqual(self.window.stack.get_visible_child_name(), "empty")
        self.assertEqual(self.window.start_button.get_label(), "Start")
        self.assertEqual(self.window.selected_target(), "en")

    def test_transcript_holds_only_the_translation(self) -> None:
        self.window._append_phrase(Phrase(text="Hello there.", language="es"), "en")
        self.assertEqual(self.window.stack.get_visible_child_name(), "transcript")
        self.assertEqual(self.text(), "Hello there.\n")

    def test_untranslatable_phrase_is_marked(self) -> None:
        self.window._append_phrase(
            Phrase("Kia ora", "mi", "Kia ora", untranslated=True), "fr"
        )
        self.assertIn("can't translate from Maori", self.text())

    def test_long_transcripts_are_trimmed(self) -> None:
        for index in range(450):
            self.window._append_translation(f"line {index}")
        self.assertLessEqual(self.window.buffer.get_line_count(), 400)
        self.assertIn("line 449", self.text())

    def test_clear_returns_to_empty_page(self) -> None:
        self.window._append_translation("Hello there.")
        self.window._clear_transcript(None)
        self.assertEqual(self.text(), "")
        self.assertEqual(self.window.stack.get_visible_child_name(), "empty")

    def test_running_ui_locks_settings(self) -> None:
        self.window._set_running_ui(True)
        self.assertEqual(self.window.start_button.get_label(), "Stop")
        self.assertTrue(self.window.start_button.has_css_class("destructive-action"))
        self.assertFalse(self.window.target_dropdown.get_sensitive())
        self.assertFalse(self.window.from_dropdown.get_sensitive())
        self.window._stop_session()
        self.assertEqual(self.window.start_button.get_label(), "Start")
        self.assertTrue(self.window.source_dropdown.get_sensitive())

    def test_target_choice_is_saved_and_picks_models(self) -> None:
        self.assertEqual(self.window.required_models(), (models.WHISPER_SMALL, None))
        self.select_target("fr")
        self.assertEqual(self.store.get("target_language"), "fr")
        self.assertEqual(
            self.window.required_models(), (models.WHISPER_SMALL, models.NLLB_600M)
        )
        self.assertIn("NLLB-200 600M", self.window.models_label.get_text())
        self.assertIn("download needed", self.window.models_label.get_text())

    def test_m2m_cannot_target_unsupported_language(self) -> None:
        self.store.set("translation_model", models.M2M100_418M.id)
        self.select_target("mi")
        self.window._on_start_clicked(None)
        self.assertEqual(self.window.state, IDLE)
        self.assertIn("can't translate into Maori", self.window.banner.get_title())

    def test_failed_download_reports_and_resets(self) -> None:
        self.window._on_start_clicked(None)
        self.assertEqual(self.window.state, "downloading")
        self.assertTrue(self.window.progress.get_visible())
        for _ in range(50):
            spin(0.1)
            if self.window.state == IDLE:
                break
        self.assertEqual(self.window.state, IDLE)
        self.assertTrue(self.window.banner.get_revealed())
        self.assertIn("Couldn't download Small", self.window.banner.get_title())

    def test_preferences_dialog_lists_models(self) -> None:
        dialog = PreferencesDialog(
            self.store, in_use=lambda _s: False, on_changed=lambda: None
        )
        speech = dialog.speech_group
        self.assertEqual(
            speech.choice_row.get_model().get_n_items(), len(models.SPEECH_MODELS)
        )
        self.assertEqual(speech.selected(), models.WHISPER_SMALL)
        self.assertTrue(speech.download_button.get_visible())
        speech.choice_row.set_selected(models.SPEECH_MODELS.index(models.WHISPER_TINY))
        self.assertEqual(self.store.get("speech_model"), models.WHISPER_TINY.id)

    def test_parakeet_needs_a_translation_model_for_english(self) -> None:
        self.store.set("speech_model", models.PARAKEET_V3.id)
        self.assertEqual(
            self.window.required_models(), (models.PARAKEET_V3, models.NLLB_600M)
        )

    def test_parakeet_without_onnxruntime_is_refused(self) -> None:
        self.store.set("speech_model", models.PARAKEET_V3.id)
        with patch("importlib.util.find_spec", return_value=None):
            self.window._refresh_models_label()
            self.assertIn("unavailable", self.window.models_label.get_text())
            self.window._on_start_clicked(None)
            self.assertEqual(self.window.state, IDLE)
            self.assertIn("needs onnxruntime", self.window.banner.get_title())

            dialog = PreferencesDialog(
                self.store, in_use=lambda _s: False, on_changed=lambda: None
            )
            self.assertFalse(dialog.speech_group.download_button.get_sensitive())

    def test_source_defaults_to_auto_and_is_saved(self) -> None:
        self.assertEqual(self.window.selected_source(), languages.AUTO)
        self.select_source("es")
        self.assertEqual(self.store.get("source_language"), "es")
        self.assertEqual(
            TranslatorWindow(self.app, store=self.store).selected_source(), "es"
        )

    def test_source_same_as_target_needs_no_translation_model(self) -> None:
        self.select_target("fr")
        self.select_source("fr")
        self.assertEqual(self.window.required_models(), (models.WHISPER_SMALL, None))

    def test_parakeet_refuses_a_language_it_cannot_hear(self) -> None:
        self.store.set("speech_model", models.PARAKEET_V3.id)
        self.select_source("ja")
        self.window._on_start_clicked(None)
        self.assertEqual(self.window.state, IDLE)
        self.assertIn("can't recognise Japanese", self.window.banner.get_title())

    def test_m2m_refuses_a_source_it_cannot_translate(self) -> None:
        self.store.set("translation_model", models.M2M100_418M.id)
        self.select_target("fr")
        self.select_source("mi")
        self.window._on_start_clicked(None)
        self.assertEqual(self.window.state, IDLE)
        self.assertIn("can't translate from Maori", self.window.banner.get_title())

    def test_actions_exist(self) -> None:
        self.assertIsNotNone(self.window.lookup_action("about"))
        self.assertIsNotNone(self.window.lookup_action("preferences"))


if __name__ == "__main__":
    unittest.main()
