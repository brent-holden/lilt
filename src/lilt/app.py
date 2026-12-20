"""Application entry point."""

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from . import APP_ID, APP_NAME, __version__, models
from .window import TranslatorWindow


class LiltApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self._add_action("quit", self._quit, ["<primary>q"])

    def _add_action(self, name, callback, shortcuts=None) -> None:
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f"app.{name}", shortcuts)

    def _quit(self, _action, _parameter) -> None:
        self.quit()

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            models.remove_partial_downloads()
            window = TranslatorWindow(self)
        window.present()


def _add_development_icon_path() -> None:
    """Make the app icon available when running from a source checkout."""
    display = Gdk.Display.get_default()
    if display is None:
        return
    icons = Path(__file__).resolve().parents[2] / "data" / "icons"
    if icons.is_dir():
        Gtk.IconTheme.get_for_display(display).add_search_path(str(icons))


def main() -> int:
    if "--version" in sys.argv[1:]:
        print(f"lilt {__version__}")
        return 0
    GLib.set_prgname(APP_ID)
    GLib.set_application_name(APP_NAME)
    app = LiltApplication()
    _add_development_icon_path()
    return app.run(None)
