"""Main GTK/libadwaita window."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk

from . import (
    APP_ID,
    APP_NAME,
    AUTHOR,
    AUTHOR_EMAIL,
    HOMEPAGE,
    __version__,
    languages,
    models,
)
from .audio import AudioCapture
from .models import Download, ModelSpec
from .session import Phrase, TranscriptionSession
from .settings import SettingsStore
from .translator import supports

INPUTS = [("system", "System audio"), ("microphone", "Microphone")]

IDLE, DOWNLOADING, LOADING, LISTENING = "idle", "downloading", "loading", "listening"


class TranslatorWindow(Adw.ApplicationWindow):
    def __init__(
        self, application: Adw.Application, store: SettingsStore | None = None
    ) -> None:
        super().__init__(application=application)
        self.set_title(APP_NAME)
        self.set_default_size(780, 560)

        self.store = store or SettingsStore()
        self.state = IDLE
        self.session: TranscriptionSession | None = None
        self.capture: AudioCapture | None = None
        self._downloads: list[Download] = []
        self._needed: list[ModelSpec] = []

        self._build_ui()
        self._add_window_actions()
        self._refresh_models_label()
        self.connect("close-request", self._on_close_request)

    # ------------------------------------------------------------------ UI

    def _add_window_actions(self) -> None:
        for name, callback in (
            ("about", self._on_about),
            ("preferences", self._on_preferences),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        app = self.get_application()
        if app is not None:
            app.set_accels_for_action("win.preferences", ["<primary>comma"])

    def _build_ui(self) -> None:
        header = Adw.HeaderBar()
        header.set_title_widget(
            Adw.WindowTitle(title=APP_NAME, subtitle="Live translation")
        )

        menu = Gio.Menu()
        section = Gio.Menu()
        section.append("Preferences", "win.preferences")
        section.append("About Lilt", "win.about")
        menu.append_section(None, section)
        header.pack_end(
            Gtk.MenuButton(
                icon_name="open-menu-symbolic",
                menu_model=menu,
                tooltip_text="Main Menu",
            )
        )

        self.start_button = Gtk.Button(label="Start")
        self.start_button.add_css_class("suggested-action")
        self.start_button.add_css_class("pill")
        self.start_button.connect("clicked", self._on_start_clicked)
        header.pack_end(self.start_button)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        self.banner = Adw.Banner()
        self.banner.set_button_label("Dismiss")
        self.banner.connect("button-clicked", lambda banner: banner.set_revealed(False))
        content.append(self.banner)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for side in ("top", "bottom"):
            getattr(controls, f"set_margin_{side}")(12)
        controls.set_margin_start(16)
        controls.set_margin_end(16)

        controls.append(Gtk.Label(label="Input"))
        self.source_dropdown = Gtk.DropDown.new_from_strings(
            [label for _, label in INPUTS]
        )
        input_ids = [mode for mode, _ in INPUTS]
        current_input = self.store.get("input")
        self.source_dropdown.set_selected(
            input_ids.index(current_input) if current_input in input_ids else 0
        )
        self.source_dropdown.set_tooltip_text(
            "System audio captures the default output; Microphone captures the default input"
        )
        self.source_dropdown.connect(
            "notify::selected",
            lambda *_: self.store.set("input", self.selected_input()),
        )
        controls.append(self.source_dropdown)

        spacer = Gtk.Box(hexpand=True)
        controls.append(spacer)

        controls.append(Gtk.Label(label="Translate from"))
        self.from_dropdown = _language_dropdown(
            ["Auto-detect"] + [lang.display for lang in languages.TARGETS],
            "The language being spoken or sung. Auto-detect works it out "
            "phrase by phrase; choose one if detection guesses wrong.",
        )
        from_codes = [languages.AUTO] + [lang.code for lang in languages.TARGETS]
        current_source = self.store.get("source_language")
        self.from_dropdown.set_selected(
            from_codes.index(current_source) if current_source in from_codes else 0
        )
        self.from_dropdown.connect("notify::selected", self._on_source_selected)
        controls.append(self.from_dropdown)

        controls.append(Gtk.Label(label="to"))
        self.target_dropdown = _language_dropdown(
            [lang.display for lang in languages.TARGETS],
            "The language to show the translation in",
        )
        codes = [lang.code for lang in languages.TARGETS]
        current_target = self.store.get("target_language")
        self.target_dropdown.set_selected(
            codes.index(current_target)
            if current_target in codes
            else codes.index(languages.DEFAULT_TARGET)
        )
        self.target_dropdown.connect("notify::selected", self._on_target_selected)
        controls.append(self.target_dropdown)
        content.append(controls)

        self.stack = Gtk.Stack(
            vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE
        )

        self.status_page = Adw.StatusPage(icon_name="audio-speakers-symbolic")
        self.progress = Gtk.ProgressBar(
            show_text=True, visible=False, halign=Gtk.Align.CENTER, width_request=320
        )
        self.status_page.set_child(self.progress)
        self.stack.add_named(self.status_page, "empty")

        self.buffer = Gtk.TextBuffer()
        self.buffer.create_tag("translation", scale=1.18, pixels_below_lines=10)
        self.buffer.create_tag(
            "note", scale=0.85, style=2, foreground="#888888"
        )  # italic

        self.transcript = Gtk.TextView(
            buffer=self.buffer,
            editable=False,
            cursor_visible=False,
            wrap_mode=Gtk.WrapMode.WORD_CHAR,
            top_margin=20,
            bottom_margin=20,
            left_margin=20,
            right_margin=20,
        )
        scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scrolled.set_child(self.transcript)
        scrolled.add_css_class("card")
        scrolled.set_margin_start(16)
        scrolled.set_margin_end(16)
        scrolled.set_margin_bottom(8)
        self.stack.add_named(scrolled, "transcript")
        content.append(self.stack)

        status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        status_bar.set_margin_top(8)
        status_bar.set_margin_bottom(10)
        status_bar.set_margin_start(16)
        status_bar.set_margin_end(12)

        self.spinner = Gtk.Spinner()
        status_bar.append(self.spinner)
        self.status_label = Gtk.Label(label="Ready", xalign=0, hexpand=True)
        self.status_label.add_css_class("dim-label")
        status_bar.append(self.status_label)

        self.models_button = Gtk.Button(tooltip_text="Choose and download models")
        self.models_button.add_css_class("flat")
        self.models_button.set_action_name("win.preferences")
        self.models_label = Gtk.Label()
        self.models_label.add_css_class("dim-label")
        self.models_button.set_child(self.models_label)
        status_bar.append(self.models_button)

        self.clear_button = Gtk.Button(label="Clear")
        self.clear_button.add_css_class("flat")
        self.clear_button.connect("clicked", self._clear_transcript)
        status_bar.append(self.clear_button)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.set_content(content)
        toolbar.add_bottom_bar(status_bar)
        self.set_content(toolbar)
        self._show_idle_page()

    # ------------------------------------------------------------------ choices

    def selected_input(self) -> str:
        return INPUTS[self.source_dropdown.get_selected()][0]

    def selected_source(self) -> str:
        """languages.AUTO, or the language chosen under Translate from."""
        index = self.from_dropdown.get_selected()
        if 1 <= index <= len(languages.TARGETS):
            return languages.TARGETS[index - 1].code
        return languages.AUTO

    def selected_target(self) -> str:
        index = self.target_dropdown.get_selected()
        if 0 <= index < len(languages.TARGETS):
            return languages.TARGETS[index].code
        return languages.DEFAULT_TARGET

    def required_models(self) -> tuple[ModelSpec, ModelSpec | None]:
        speech = models.get(self.store.get("speech_model"), models.SPEECH)
        translation = None
        if models.needs_translation_model(
            speech, self.selected_target(), self.selected_source()
        ):
            translation = models.get(
                self.store.get("translation_model"), models.TRANSLATION
            )
        return speech, translation

    def model_in_use(self, spec: ModelSpec) -> bool:
        return self.state != IDLE and spec in self._needed

    def _on_source_selected(self, *_args) -> None:
        self.store.set("source_language", self.selected_source())
        self._refresh_models_label()

    def _on_target_selected(self, *_args) -> None:
        self.store.set("target_language", self.selected_target())
        self._refresh_models_label()

    def _refresh_models_label(self) -> None:
        speech, translation = self.required_models()
        parts = [speech.label]
        if translation is not None:
            parts.append(translation.label)
        missing = [s for s in (speech, translation) if s and not models.is_installed(s)]
        text = " + ".join(parts)
        if models.missing_runtime(speech):
            text += " · unavailable"
        elif missing:
            text += " · download needed"
        self.models_label.set_text(text)

    # ------------------------------------------------------------------ start/stop

    def _on_start_clicked(self, _button: Gtk.Button | None) -> None:
        if self.state != IDLE:
            self._stop_session()
            return

        self.banner.set_revealed(False)
        speech, translation = self.required_models()
        target = self.selected_target()
        source = self.selected_source()
        if (
            source != languages.AUTO
            and speech.hears is not None
            and source not in speech.hears
        ):
            self._show_error(
                f"{speech.label} can't recognise {languages.name(source)}. Choose "
                "Auto-detect, or a Whisper model in Preferences."
            )
            return
        if (
            translation is not None
            and source != languages.AUTO
            and not supports(translation, source)
        ):
            self._show_error(
                f"{translation.label} can't translate from {languages.name(source)}. "
                "Choose an NLLB-200 model in Preferences."
            )
            return
        if translation is not None and not supports(translation, target):
            self._show_error(
                f"{translation.label} can't translate into {languages.name(target)}. "
                "Choose an NLLB-200 model in Preferences."
            )
            return

        problem = models.missing_runtime(speech)
        if problem:
            self._show_error(f"{problem}. Choose a Whisper model in Preferences.")
            return

        self._needed = [spec for spec in (speech, translation) if spec is not None]
        missing = [spec for spec in self._needed if not models.is_installed(spec)]
        if missing:
            self._download(missing)
        else:
            self._load_session()

    def _download(self, missing: list[ModelSpec]) -> None:
        self._set_state(DOWNLOADING)
        total = sum(spec.download_bytes for spec in missing)
        names = " and ".join(f"{spec.label} ({spec.size_label})" for spec in missing)
        self.status_page.set_icon_name("folder-download-symbolic")
        self.status_page.set_title("Downloading models")
        self.status_page.set_description(
            f"{names}. Models download once and stay on this computer."
        )
        self.stack.set_visible_child_name("empty")
        self.progress.set_visible(True)
        self.progress.set_fraction(0)
        self.progress.set_text("0%")
        self._set_status("Downloading models…", busy=True)

        def progress(_fraction: float) -> None:
            if self.state != DOWNLOADING:
                return
            done = sum(
                job.fraction * job.spec.download_bytes for job in self._downloads
            )
            fraction = done / total if total else 0
            self.progress.set_fraction(fraction)
            self.progress.set_text(f"{int(fraction * 100)}%")

        def done(error: str | None) -> None:
            if self.state != DOWNLOADING:
                return
            if error:
                failed = [
                    job for job in self._downloads if not models.is_installed(job.spec)
                ]
                self._stop_session()
                if error != "Cancelled":
                    label = failed[0].spec.label if failed else "a model"
                    self._show_error(f"Couldn't download {label}: {error}")
                return
            self._refresh_models_label()
            if all(models.is_installed(spec) for spec in self._needed):
                self._downloads = []
                self._load_session()

        self._downloads = [Download.start(spec, progress, done) for spec in missing]

    def _load_session(self) -> None:
        speech, translation = self.required_models()
        session = TranscriptionSession(
            speech=speech,
            target=self.selected_target(),
            translation=translation,
            source=self.selected_source(),
            on_ready=self._on_session_ready,
            on_phrase=self._on_session_phrase,
            on_error=self._on_session_error,
        )
        self.session = session
        self._set_state(LOADING)
        self.progress.set_visible(False)
        self._set_status("Loading models…", busy=True)
        self.status_page.set_icon_name("audio-speakers-symbolic")
        self.status_page.set_title("Loading models")
        self.status_page.set_description("Audio stays on this device.")
        session.start()

    def _on_session_ready(self, session: TranscriptionSession) -> bool:
        if session is not self.session:
            return False
        try:
            capture = AudioCapture(
                mode=self.selected_input(),
                on_audio=session.submit_audio,
                on_error=lambda message: self._on_session_error(session, message),
            )
            capture.start()
        except Exception as exc:  # noqa: BLE001 — surface backend setup failures.
            self._on_session_error(session, str(exc))
            return False

        self.capture = capture
        self._set_state(LISTENING)
        self._set_status(f"Listening · {_route(session)}", True)
        if self.stack.get_visible_child_name() == "empty":
            self.status_page.set_title("Listening…")
            detail = (
                "The spoken language is detected automatically."
                if session.source == languages.AUTO
                else f"Listening for {languages.name(session.source)}."
            )
            self.status_page.set_description(
                f"Translations appear here as phrases are recognised. {detail}"
            )
        return False

    def _on_session_phrase(self, session: TranscriptionSession, phrase: Phrase) -> bool:
        if session is not self.session:
            return False
        self._append_phrase(phrase, session.target)
        if session.source == languages.AUTO and phrase.language:
            self._set_status(
                f"Listening · heard {languages.name(phrase.language)}"
                f" → {languages.name(session.target)}",
                busy=True,
            )
        return False

    def _on_session_error(self, session: TranscriptionSession, message: str) -> bool:
        if session is not self.session:
            return False
        self._stop_session()
        self._show_error(message)
        return False

    def _stop_session(self) -> None:
        session, capture = self.session, self.capture
        self.session = None
        self.capture = None
        if capture is not None:
            capture.stop()
        if session is not None:
            session.stop()
        for job in self._downloads:
            job.cancel()
        self._downloads = []
        self._needed = []
        self._set_state(IDLE)
        self._set_status("Ready", busy=False)
        self._show_idle_page()
        self._refresh_models_label()

    # ------------------------------------------------------------------ transcript

    def _append_phrase(self, phrase: Phrase, target: str) -> None:
        if self.stack.get_visible_child_name() != "transcript":
            self.stack.set_visible_child_name("transcript")
        # Only the translation goes in the transcript so copied text is clean;
        # the detected language is shown in the status bar instead.
        end = self.buffer.get_end_iter()
        self.buffer.insert_with_tags_by_name(end, phrase.text, "translation")
        if phrase.untranslated:
            self.buffer.insert_with_tags_by_name(
                end,
                f"  (can't translate from {languages.name(phrase.language)})",
                "note",
            )
        self.buffer.insert_with_tags_by_name(end, "\n", "translation")

        line_count = self.buffer.get_line_count()
        if line_count > 400:
            _found, cutoff = self.buffer.get_iter_at_line(line_count - 300)
            self.buffer.delete(self.buffer.get_start_iter(), cutoff)

        mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
        self.transcript.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
        self.buffer.delete_mark(mark)

    def _append_translation(self, text: str) -> None:
        self._append_phrase(Phrase(text=text, language=""), self.selected_target())

    def _clear_transcript(self, _button: Gtk.Button | None) -> None:
        self.buffer.delete(self.buffer.get_start_iter(), self.buffer.get_end_iter())
        self.stack.set_visible_child_name("empty")

    # ------------------------------------------------------------------ state

    def _set_state(self, state: str) -> None:
        self.state = state
        running = state != IDLE
        self.start_button.set_label("Stop" if running else "Start")
        if running:
            self.start_button.remove_css_class("suggested-action")
            self.start_button.add_css_class("destructive-action")
        else:
            self.start_button.remove_css_class("destructive-action")
            self.start_button.add_css_class("suggested-action")
        self.source_dropdown.set_sensitive(not running)
        self.from_dropdown.set_sensitive(not running)
        self.target_dropdown.set_sensitive(not running)

    def _set_running_ui(self, running: bool) -> None:
        self._set_state(LISTENING if running else IDLE)

    def _show_idle_page(self) -> None:
        self.progress.set_visible(False)
        self.status_page.set_icon_name("audio-speakers-symbolic")
        self.status_page.set_title("Ready when you are")
        self.status_page.set_description(
            "Play something in any language, then press Start. "
            "Lilt detects the language for you, or choose it under Translate from."
        )

    def _set_status(self, message: str, busy: bool) -> None:
        self.status_label.set_text(message)
        self.spinner.set_spinning(busy)

    def _show_error(self, message: str) -> None:
        self.banner.set_title(message)
        self.banner.set_revealed(True)
        self._set_status("Stopped", busy=False)

    # ------------------------------------------------------------------ dialogs

    def _on_preferences(self, *_args) -> None:
        from .preferences import PreferencesDialog

        PreferencesDialog(
            self.store, in_use=self.model_in_use, on_changed=self._refresh_models_label
        ).present(self)

    def _on_about(self, *_args) -> None:
        about = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=APP_ID,
            version=__version__,
            developers=[f"{AUTHOR} <{AUTHOR_EMAIL}>"],
            copyright=f"© 2026 {AUTHOR}",
            comments="Live translation for everything you hear.",
            website=HOMEPAGE,
            issue_url=f"{HOMEPAGE}/issues",
            license_type=Gtk.License.GPL_3_0,
        )
        about.add_legal_section(
            "Models",
            None,
            Gtk.License.CUSTOM,
            "Lilt downloads speech and translation models when you ask for them. "
            "Each keeps the license its authors gave it, shown in Preferences: "
            "Whisper and M2M-100 are MIT; NLLB-200 is CC-BY-NC-4.0, for "
            "non-commercial use only. Parakeet TDT 0.6B v3 is © NVIDIA, CC-BY-4.0, "
            "used as converted to ONNX by Ilya Stupakov. "
            f"They are stored in {models.models_dir()}.",
        )
        about.present(self)

    def _on_close_request(self, _window: Adw.ApplicationWindow) -> bool:
        self._stop_session()
        return False


def _language_dropdown(labels: list[str], tooltip: str) -> Gtk.DropDown:
    """A searchable drop-down of language names."""
    dropdown = Gtk.DropDown(
        model=Gtk.StringList.new(labels),
        enable_search=True,
        expression=Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"),
        tooltip_text=tooltip,
    )
    dropdown.set_search_match_mode(Gtk.StringFilterMatchMode.SUBSTRING)
    return dropdown


def _route(session: TranscriptionSession) -> str:
    """'Spanish → English', or 'translating into English' when detecting."""
    target = languages.name(session.target)
    if session.source == languages.AUTO:
        return f"translating into {target}"
    if session.source == session.target:
        return f"transcribing {target}"
    return f"{languages.name(session.source)} → {target}"
