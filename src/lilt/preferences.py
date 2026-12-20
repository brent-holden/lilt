"""Preferences: choose, download and remove models (as Citeline does)."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import Adw, Gio, Gtk

from . import models
from .models import Download, ModelSpec
from .settings import SettingsStore


class ModelGroup(Adw.PreferencesGroup):
    """A model picker plus a status row with Download/Cancel/Remove."""

    def __init__(
        self,
        store: SettingsStore,
        key: str,
        kind: str,
        choices: tuple[ModelSpec, ...],
        default_id: str,
        title: str,
        description: str,
        in_use: Callable[[ModelSpec], bool],
        on_changed: Callable[[], None],
    ) -> None:
        super().__init__(title=title, description=description)
        self.store = store
        self.key = key
        self.kind = kind
        self.choices = choices
        self.default_id = default_id
        self.in_use = in_use
        self.on_changed = on_changed
        self._updating = False

        self.choice_row = Adw.ComboRow(title="Model", use_subtitle=True)
        self.choice_row.connect("notify::selected", self._on_selected)
        self.add(self.choice_row)

        self.status_row = Adw.ActionRow(title="Status", subtitle_lines=3)
        self.download_button = Gtk.Button(label="Download", valign=Gtk.Align.CENTER)
        self.download_button.add_css_class("suggested-action")
        self.download_button.connect("clicked", lambda *_: self._download())
        self.cancel_button = Gtk.Button(label="Cancel", valign=Gtk.Align.CENTER)
        self.cancel_button.connect("clicked", lambda *_: self._cancel())
        self.remove_button = Gtk.Button(
            icon_name="user-trash-symbolic",
            valign=Gtk.Align.CENTER,
            tooltip_text="Remove this model to free disk space",
        )
        self.remove_button.add_css_class("flat")
        self.remove_button.connect("clicked", lambda *_: self._remove())
        for button in (self.download_button, self.cancel_button, self.remove_button):
            self.status_row.add_suffix(button)
        self.progress = Gtk.ProgressBar(valign=Gtk.Align.CENTER, width_request=120)
        self.status_row.add_suffix(self.progress)
        self.add(self.status_row)

        self.populate()
        # Pick up downloads already running (e.g. started by pressing Start).
        for spec in self.choices:
            job = Download.running(spec)
            if job is not None:
                self._watch(job)

    # -- state ---------------------------------------------------------------

    def selected(self) -> ModelSpec:
        index = self.choice_row.get_selected()
        if 0 <= index < len(self.choices):
            return self.choices[index]
        return models.get(self.default_id, self.kind)

    def populate(self) -> None:
        current = models.get(self.store.get(self.key), self.kind)
        labels = []
        for spec in self.choices:
            label = f"{spec.label} · {spec.size_label}"
            if spec.id == self.default_id:
                label += " · recommended"
            if models.is_installed(spec):
                label += " ✓"
            labels.append(label)
        self._updating = True
        self.choice_row.set_model(Gtk.StringList.new(labels))
        self.choice_row.set_selected(self.choices.index(current))
        self._updating = False
        self.refresh()

    def refresh(self) -> None:
        spec = self.selected()
        job = Download.running(spec)
        installed = models.is_installed(spec)
        problem = models.missing_runtime(spec)
        self.download_button.set_visible(job is None and not installed)
        self.download_button.set_sensitive(not problem)
        self.cancel_button.set_visible(job is not None)
        self.progress.set_visible(job is not None)
        self.remove_button.set_visible(job is None and installed)
        self.remove_button.set_sensitive(not self.in_use(spec))
        if job is not None:
            self.progress.set_fraction(job.fraction)
            self.status_row.set_subtitle(
                f"Downloading {spec.size_label}… {int(job.fraction * 100)}%"
            )
        elif problem:
            self.status_row.set_subtitle(
                f"{spec.note}\n{problem} in this copy of Lilt; the Flatpak includes it."
            )
        elif installed:
            in_use = " · in use" if self.in_use(spec) else ""
            self.status_row.set_subtitle(
                f"{spec.note}\nInstalled ({spec.size_label}){in_use} · {spec.license}"
            )
        else:
            self.status_row.set_subtitle(
                f"{spec.note}\nNot downloaded ({spec.size_label}) · {spec.license}. "
                "Downloads automatically when you press Start."
            )

    # -- actions -------------------------------------------------------------

    def _on_selected(self, *_args) -> None:
        if self._updating:
            return
        self.store.set(self.key, self.selected().id)
        self.refresh()
        self.on_changed()

    def _download(self) -> None:
        self._watch(Download.start(self.selected()))
        self.refresh()

    def _watch(self, job: Download) -> None:
        job.listen(lambda _f: self.refresh(), self._on_download_done)

    def _on_download_done(self, error: str | None) -> None:
        self.populate()
        self.on_changed()
        if error and error != "Cancelled":
            self.status_row.set_subtitle(f"Download failed: {error}")

    def _cancel(self) -> None:
        job = Download.running(self.selected())
        if job is not None:
            job.cancel()

    def _remove(self) -> None:
        spec = self.selected()
        if self.in_use(spec):
            return
        models.remove(spec)
        self.populate()
        self.on_changed()


class PreferencesDialog(Adw.PreferencesDialog):
    def __init__(
        self,
        store: SettingsStore,
        in_use: Callable[[ModelSpec], bool],
        on_changed: Callable[[], None],
    ) -> None:
        super().__init__(title="Preferences", search_enabled=False)
        page = Adw.PreferencesPage(title="Models", icon_name="folder-download-symbolic")
        self.add(page)

        def changed() -> None:
            self._refresh_storage()
            on_changed()

        self.speech_group = ModelGroup(
            store,
            "speech_model",
            models.SPEECH,
            models.SPEECH_MODELS,
            models.DEFAULT_SPEECH,
            title="Speech recognition",
            description=(
                "Recognises what's said and detects its language. Bigger Whisper "
                "models are more accurate but need more CPU to keep up; Parakeet is "
                "fast and accurate but hears European languages only. Everything "
                "runs on this computer; audio never leaves it."
            ),
            in_use=in_use,
            on_changed=changed,
        )
        page.add(self.speech_group)

        self.translation_group = ModelGroup(
            store,
            "translation_model",
            models.TRANSLATION,
            models.TRANSLATION_MODELS,
            models.DEFAULT_TRANSLATION,
            title="Translation",
            description=(
                "Translates into languages other than English. Not needed for English "
                "with Whisper models that translate by themselves."
            ),
            in_use=in_use,
            on_changed=changed,
        )
        page.add(self.translation_group)

        storage = Adw.PreferencesGroup(title="Storage")
        self.storage_row = Adw.ActionRow(
            title="Models folder", subtitle_selectable=True
        )
        open_button = Gtk.Button(
            icon_name="folder-open-symbolic",
            valign=Gtk.Align.CENTER,
            tooltip_text="Open the models folder",
        )
        open_button.add_css_class("flat")
        open_button.connect("clicked", self._open_folder)
        self.storage_row.add_suffix(open_button)
        storage.add(self.storage_row)
        page.add(storage)
        self._refresh_storage()

    def _refresh_storage(self) -> None:
        installed = models.installed_models()
        total = sum(spec.download_bytes for spec in installed) / 1_000_000
        size = f"{total / 1000:.1f} GB" if total >= 1000 else f"{round(total)} MB"
        count = len(installed)
        self.storage_row.set_subtitle(
            f"{models.models_dir()}\n{count} model{'s' if count != 1 else ''} installed, {size}"
        )

    def _open_folder(self, *_args) -> None:
        folder = models.models_dir()
        folder.mkdir(parents=True, exist_ok=True)
        launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(str(folder)))
        launcher.launch(self.get_root(), None, None)
