#!/usr/bin/env python3
"""Render Lilt's window to docs/screenshot.png.

Run with a display available:
    .venv/bin/python scripts/screenshot.py
"""

import tempfile
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import GLib, Gtk

from lilt import languages
from lilt.app import LiltApplication
from lilt.settings import SettingsStore
from lilt.window import TranslatorWindow

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "screenshot.png"


class ScreenshotApplication(LiltApplication):
    def __init__(self) -> None:
        super().__init__()
        # A separate ID, so a running Lilt doesn't swallow the activation.
        self.set_application_id("io.github.brent_holden.LiltScreenshot")

    def do_activate(self) -> None:
        window = TranslatorWindow(
            self, store=SettingsStore(Path(tempfile.mkdtemp()) / "s.ini")
        )
        codes = [lang.code for lang in languages.TARGETS]
        window.target_dropdown.set_selected(codes.index("fr"))
        for line in (
            "Je marche dans les rues de la vieille ville la nuit.",
            "Les lumières me rappellent toi, tout ce que nous étions.",
            "Dis-moi que tu reviendras, même si c'est un mensonge.",
            "Parce que sans toi, mon cœur oublie comment danser.",
        ):
            window._append_translation(line)
        window._set_running_ui(True)
        window._set_status("Listening · heard Russian → French", busy=True)
        window.present()
        GLib.timeout_add(1500, self._capture, window)

    def _capture(self, window: TranslatorWindow) -> bool:
        try:
            paintable = Gtk.WidgetPaintable.new(window)
            snapshot = Gtk.Snapshot()
            paintable.snapshot(snapshot, window.get_width(), window.get_height())
            node = snapshot.to_node()
            renderer = Gtk.Native.get_renderer(window)
            texture = renderer.render_texture(node, None)
            OUTPUT.parent.mkdir(parents=True, exist_ok=True)
            if not texture.save_to_png(str(OUTPUT)):
                print(f"Could not write {OUTPUT}")
            else:
                print(f"Wrote {OUTPUT}")
        except Exception as exc:  # noqa: BLE001 — report any render failure.
            print(f"Screenshot failed: {exc}")
        self.quit()
        return False


if __name__ == "__main__":
    ScreenshotApplication().run(None)
