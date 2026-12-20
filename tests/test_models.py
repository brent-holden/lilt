import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gi.repository import GLib

from lilt import models
from lilt.models import Download, ModelFile, ModelSpec


def fake_spec(sizes: dict[str, int], model_id: str = "fake-model") -> ModelSpec:
    return ModelSpec(
        id=model_id,
        kind=models.SPEECH,
        family=models.WHISPER,
        label="Fake",
        note="",
        files=tuple(ModelFile("org/fake", "abc123", n, s) for n, s in sizes.items()),
        license="MIT",
    )


def run_download(spec: ModelSpec, timeout: int = 10) -> str | None:
    loop = GLib.MainLoop()
    result = {}

    def done(error):
        result["error"] = error
        loop.quit()

    Download.start(spec, None, done)
    GLib.timeout_add_seconds(timeout, loop.quit)
    loop.run()
    return result.get("error", "timeout")


class CatalogueTests(unittest.TestCase):
    def test_ids_unique_and_defaults_exist(self) -> None:
        ids = [s.id for s in models.SPEECH_MODELS + models.TRANSLATION_MODELS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(models.MODELS[models.DEFAULT_SPEECH].kind, models.SPEECH)
        self.assertEqual(
            models.MODELS[models.DEFAULT_TRANSLATION].kind, models.TRANSLATION
        )

    def test_every_model_is_pinned(self) -> None:
        for spec in models.MODELS.values():
            for f in spec.files:
                self.assertRegex(f.revision, r"^[0-9a-f]{40}$", spec.id)
                self.assertGreater(f.size, 0)

    def test_get_falls_back_to_default_for_kind(self) -> None:
        self.assertEqual(models.get("nope", models.SPEECH).id, models.DEFAULT_SPEECH)
        self.assertEqual(
            models.get(models.DEFAULT_SPEECH, models.TRANSLATION).id,
            models.DEFAULT_TRANSLATION,
        )

    def test_when_translation_model_is_needed(self) -> None:
        small, turbo = models.WHISPER_SMALL, models.WHISPER_TURBO
        self.assertFalse(models.needs_translation_model(small, "en"))
        self.assertTrue(models.needs_translation_model(small, "fr"))
        self.assertTrue(models.needs_translation_model(turbo, "en"))

    def test_sizes(self) -> None:
        self.assertEqual(models.WHISPER_SMALL.size_label, "486 MB")
        self.assertEqual(models.WHISPER_LARGE.size_label, "3.1 GB")


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.mirror = root / "mirror"
        self.models_dir = root / "models"
        files = self.mirror / "org" / "fake" / "resolve" / "abc123"
        files.mkdir(parents=True)
        (files / "model.bin").write_bytes(b"x" * 3_000_000)
        (files / "config.json").write_bytes(b"{}")
        env = {
            "LILT_MODELS_DIR": str(self.models_dir),
            "LILT_MODEL_MIRROR": self.mirror.as_uri(),
        }
        self.env = patch.dict(os.environ, env)
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def test_download_installs_atomically(self) -> None:
        spec = fake_spec({"model.bin": 3_000_000, "config.json": 2})
        self.assertFalse(models.is_installed(spec))
        self.assertIsNone(run_download(spec))
        self.assertTrue(models.is_installed(spec))
        self.assertEqual(list(self.models_dir.glob(".partial-*")), [])
        models.remove(spec)
        self.assertFalse(models.is_installed(spec))

    def test_wrong_size_is_rejected(self) -> None:
        spec = fake_spec({"model.bin": 999, "config.json": 2})
        error = run_download(spec)
        self.assertIn("expected 999", error)
        self.assertFalse(models.is_installed(spec))
        self.assertEqual(list(self.models_dir.glob(".partial-*")), [])

    def test_missing_file_reports_error(self) -> None:
        spec = fake_spec({"missing.bin": 10})
        self.assertIsNotNone(run_download(spec))
        self.assertFalse(models.is_installed(spec))

    def test_partial_downloads_are_cleaned_up(self) -> None:
        stale = self.models_dir / ".partial-whisper-small-abcd"
        stale.mkdir(parents=True)
        models.remove_partial_downloads()
        self.assertFalse(stale.exists())


if __name__ == "__main__":
    unittest.main()
