# Lilt

**Live translation for everything you hear.**

Lilt is a GNOME app that listens to an audio input, detects the language
being spoken or sung, and shows a live translation into the language you
choose in its own window. Speech recognition and translation run locally with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper),
[CTranslate2](https://github.com/OpenNMT/CTranslate2) and, for NVIDIA's
Parakeet, [ONNX Runtime](https://onnxruntime.ai/); your audio is not uploaded.

![Lilt translating audio into English](docs/screenshot.png)

## Features

- **System audio** capture from the default output's monitor
- **Microphone** capture from the default input
- **Automatic language detection**, phrase by phrase, so a song that switches
  from Spanish to Russian just works. The status bar shows the language Lilt
  heard; the transcript holds only the translation, so copied text is clean.
  If detection guesses wrong, choose the language under **Translate from**
- **Translate into about 100 languages**, chosen from a searchable list
- **Install several models** and switch between them in Preferences, as in
  Citeline: download, see what's installed and how big it is, remove what you
  don't need. Choose Whisper for ~100 languages, or NVIDIA's Parakeet for very
  fast recognition of 25 European languages
- Everything runs on this computer, with light and dark style support

The default capture device is resolved when you press **Start**. If you change
the system output or input, stop and start the session again.

## Install

### Flatpak

```bash
flatpak install --user https://brent-holden.github.io/lilt/lilt.flatpakref
```

This installs from Lilt's own Flatpak repository (signed, on GitHub Pages),
so updates arrive with `flatpak update` and in GNOME Software. It also adds
Flathub, for the GNOME 51 runtime. Run it from the app grid, or
`flatpak run io.github.brent_holden.Lilt`.

To build it yourself instead:

```bash
git clone https://github.com/brent-holden/lilt.git
cd lilt
flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51   # once
flatpak/build.sh            # build + install for your user
flatpak/build.sh --bundle   # also write dist/lilt-<version>.flatpak
flatpak/publish-repo.sh     # maintainers: publish to the Flatpak repository
                            # (site/index.html becomes its landing page)
```

The build vendors the Python dependencies, so only the first build needs
network access to download them. A bundle installs on another machine with
`flatpak install --user lilt-<version>.flatpak`, but doesn't update itself.

The Flatpak needs network access at runtime only to download models on first
use. Audio is processed inside the sandbox.

### RPM (Fedora)

Download `lilt-<version>-1.fc45.x86_64.rpm` from the
[latest release](https://github.com/brent-holden/lilt/releases/latest), then:

```bash
sudo dnf install ./lilt-*.rpm
```

The RPM recommends `python3-onnxruntime` for Parakeet; Whisper works without
it. To build it yourself: `packaging/build-rpm.sh`.

### DEB (Debian/Ubuntu)

Download `lilt_<version>-1_amd64.deb` from the
[latest release](https://github.com/brent-holden/lilt/releases/latest), then:

```bash
sudo apt install ./lilt_*_amd64.deb
```

To build it yourself: `packaging/build-deb.sh`. It uses a clean Ubuntu 26.04
container when podman or docker is available, so its native Python wheels
match the target system.

### From the checkout (no Flatpak)

Install the system pieces and [uv](https://docs.astral.sh/uv/), then:

```bash
sudo dnf install python3 python3-gobject gtk4 libadwaita \
  gstreamer1-plugins-base gstreamer1-plugins-good pipewire-pulseaudio
./install.sh
```

This installs a `lilt` command in `~/.local/bin`, an app-menu launcher, and
the icon. Re-run it after changes. On Python 3.15, Parakeet also needs
`sudo dnf install python3-onnxruntime`. Use one install method or the other:
the `install.sh` launcher in `~/.local` takes priority in the app menu over
the Flatpak. Remove those files with:

```bash
./install.sh --uninstall
```

The Python environment and downloaded models are left in place.

## Using it

1. Start music or speech in any language.
2. Choose **System audio** to hear the default output, or **Microphone** for
   the default input.
3. Pick a language under **to**. Leave **Translate from** on **Auto-detect**,
   or choose the language being spoken if you know it: Lilt then skips
   detection, which helps with short phrases and heavily produced vocals.
   Choosing the same language on both sides just transcribes.
4. Press **Start**. Models you don't have yet are downloaded first, with
   progress, then Lilt starts listening.

Lilt sends audio to the models in phrases of 2.5–8 seconds, cut at natural
pauses where it can. Whole phrases translate much better than single words, so
translations trail the audio by a few seconds.

## Models

Open **Preferences** (<kbd>Ctrl</kbd>+<kbd>,</kbd>, or click the model names in
the status bar) to choose, download, and remove models. They are stored in
`~/.local/share/lilt/models` (Flatpak:
`~/.var/app/io.github.brent_holden.Lilt/data/lilt/models`), and every
download is pinned to an exact Hugging Face commit and checked by size.

**Speech recognition** hears the audio and detects its language:

| Model | Download | Notes |
|-------|----------|-------|
| Tiny | 78 MB | Fastest, least accurate |
| Base | 148 MB | Fast |
| Small | 486 MB | **Recommended.** Balanced speed and accuracy |
| Medium | 1.5 GB | More accurate, needs a fast CPU |
| Large v3 Turbo | 1.6 GB | Accurate and fairly fast; can't translate by itself |
| Large v3 | 3.1 GB | Most accurate; too slow for live use on most CPUs |
| Parakeet v3 | 667 MB | NVIDIA's model. Very fast and accurate, 25 European languages only; can't translate by itself |

The Whisper models are MIT-licensed. Parakeet TDT 0.6B v3 is © NVIDIA,
CC-BY-4.0, in [Ilya Stupakov's ONNX conversion](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx),
run with [onnx-asr](https://github.com/istupakov/onnx-asr). Parakeet hears
Bulgarian, Croatian, Czech, Danish, Dutch, English, Estonian, Finnish, French,
German, Greek, Hungarian, Italian, Latvian, Lithuanian, Maltese, Polish,
Portuguese, Romanian, Russian, Slovak, Slovenian, Spanish, Swedish and
Ukrainian. It doesn't say which language it heard, so Lilt tells from the
transcript's letters and common words. It needs ONNX Runtime: included in the
Flatpak and DEB, recommended by the RPM.

**Translation** is used for every target language except English, and for
English with Large v3 Turbo or Parakeet:

| Model | Download | Languages | License |
|-------|----------|-----------|---------|
| NLLB-200 600M | 631 MB | 200 | CC-BY-NC-4.0, **non-commercial use only**. Recommended |
| NLLB-200 1.3B | 1.4 GB | 200 | CC-BY-NC-4.0, **non-commercial use only**. Better, slower |
| M2M-100 418M | 975 MB | 100 | MIT |

Into English with any other Whisper model, Whisper translates directly in one
pass and no translation model is needed. Otherwise the speech model
transcribes in the language it hears, and the translation model translates
the text. Speech already in the target language is shown as is.

## Development

```bash
uv venv --system-site-packages .venv
uv pip install --python .venv/bin/python \
  --overrides requirements-overrides.txt --editable .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q src tests
uvx ruff check src tests
uvx ruff format --check src tests
```

GUI tests need a display; without one, run them under Xvfb:
`xvfb-run -a .venv/bin/python -m unittest tests.test_gui_smoke`.
Regenerate `docs/screenshot.png` with `.venv/bin/python scripts/screenshot.py`.

### Dependencies and onnxruntime

faster-whisper lists `onnxruntime`, but only uses it for its optional VAD
filter, which Lilt disables. Parakeet does need it, but onnxruntime has no
Python 3.15 wheels yet. So:

- `requirements-runtime.txt` asks for onnxruntime only below Python 3.15.
  Lilt offers Parakeet only when `onnxruntime` imports, and Preferences says
  so otherwise.
- The checkout install uses `requirements-overrides.txt` to skip it on 3.15.
- The Flatpak and RPM/DEB builds install faster-whisper with `--no-deps`, then
  the rest of its dependencies from `requirements-runtime.txt`. **Keep that
  file's version ranges in sync with faster-whisper's own requirements** when
  upgrading it. An unpinned `tokenizers` 1.x breaks model loading.

The RPM and DEB bundle these Python dependencies privately in
`/usr/lib/lilt/python`, so they never touch system Python packages.

### Architecture

```text
PipeWire/PulseAudio
        ↓
GStreamer pulsesrc → mono 16 kHz PCM
        ↓
Phrases cut at pauses (2.5–8 s)
        ↓
faster-whisper ──(into English)──────────────────────┐
  or Parakeet   (other targets: transcribe + language) │
        ↓                                              │
NLLB-200 / M2M-100 via CTranslate2                     │
        ↓                                              ↓
GTK text buffer, one translated line per phrase
```

- `audio.py` resolves the default device and owns the GStreamer pipeline.
- `session.py` cuts phrases, runs recognition and translation off the UI
  thread, filters Whisper hallucinations, and steadies language detection.
- `speech.py` wraps the Whisper and Parakeet engines behind one interface;
  `textlang.py` tells which language a Parakeet transcript is in.
- `models.py` is the model catalogue and downloader.
- `translator.py` wraps NLLB-200/M2M-100; `languages.py` maps Whisper's
  language codes to theirs.
- `preferences.py` is the model manager; `settings.py` stores choices in
  `~/.config/lilt/settings.ini`.
- `window.py` owns the main window and session lifecycle; `app.py` defines the
  libadwaita application.

Point `LILT_MODELS_DIR` at another folder to keep models elsewhere, and
`LILT_MODEL_MIRROR` at a mirror (or a `file://` tree) to download from it.

## Known limitations

- Music, overlapping singers, and heavy instrumentation reduce recognition
  quality.
- Language detection runs per phrase and can pick a near neighbour on short
  phrases (Latin for Spanish, say). When it's unsure and the language it last
  heard is a close runner-up, Lilt retries in that language. With Parakeet, a
  phrase with nothing language-specific ("Okay") keeps the last language.
  Choosing the language under **Translate from** avoids all of this.
- A phrase that spans a language switch is translated as one language.
- There is no vocal isolation, transcript export, or persistent history yet.
- The app follows the default device at session start; it does not migrate an
  active stream when devices change.

## License

Copyright © 2026 Brent Holden.

Lilt is licensed under the GNU General Public License v3.0 or later. See
[LICENSE](LICENSE).