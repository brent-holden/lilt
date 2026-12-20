"""Persistent settings backed by a GLib keyfile (~/.config/lilt/settings.ini)."""

from __future__ import annotations

import os
from pathlib import Path

from gi.repository import GLib

from . import languages, models

DEFAULTS: dict[str, str] = {
    "input": "system",  # "system" (default output's monitor) or "microphone"
    "source_language": languages.AUTO,  # "auto" or a Whisper code
    "target_language": languages.DEFAULT_TARGET,  # Whisper code; see languages.py
    "speech_model": models.DEFAULT_SPEECH,  # model id; see models.py
    "translation_model": models.DEFAULT_TRANSLATION,
}

_GROUP = "Settings"


def _default_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(config_home) / "lilt" / "settings.ini"


class SettingsStore:
    """A small string keyfile store; falls back to defaults on any problem."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or _default_path()
        self._keyfile = GLib.KeyFile()
        try:
            self._keyfile.load_from_file(
                str(self.path), GLib.KeyFileFlags.KEEP_COMMENTS
            )
        except GLib.Error:
            self._keyfile = GLib.KeyFile()

    def get(self, key: str) -> str:
        try:
            return self._keyfile.get_string(_GROUP, key)
        except GLib.Error:
            return DEFAULTS[key]

    def set(self, key: str, value: str) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        if self.get(key) == value:
            return
        self._keyfile.set_string(_GROUP, key, value)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._keyfile.save_to_file(str(self.path))
        except (GLib.Error, OSError):
            pass  # a read-only config dir shouldn't stop translation
