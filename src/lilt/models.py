"""Models: the catalogue, where they live, how to fetch and remove them.

Lilt uses two kinds of model, all run locally:

- Speech models recognise speech. Whisper (CTranslate2) detects the language
  itself and most sizes can translate straight into English. Parakeet (ONNX
  Runtime) is much faster but hears 25 European languages and only
  transcribes; Lilt tells the language from the transcript.
- Translation models (NLLB-200, M2M-100) translate the recognised text into
  any other language, or into English for speech models that can't.

Models are downloaded on demand (never bundled) from Hugging Face, pinned to
an exact commit, into $XDG_DATA_HOME/lilt/models/<id>/. Sizes were measured
from the pinned revisions.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import tempfile
import threading
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from gi.repository import GLib

SPEECH, TRANSLATION = "speech", "translation"
WHISPER, PARAKEET, NLLB, M2M100 = "whisper", "parakeet", "nllb", "m2m100"

HUGGING_FACE = "https://huggingface.co"


@dataclass(frozen=True)
class ModelFile:
    repo: str
    revision: str
    name: str
    size: int


@dataclass(frozen=True)
class ModelSpec:
    id: str
    kind: str  # SPEECH or TRANSLATION
    family: str  # WHISPER, PARAKEET, NLLB or M2M100
    label: str
    note: str
    files: tuple[ModelFile, ...]
    license: str
    translates: bool = True  # speech models: can translate into English itself
    hears: frozenset[str] | None = None  # speech languages; None: all of Whisper's
    runtime: str = ""  # Python module the model needs beyond the basics

    @property
    def download_bytes(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def download_mb(self) -> int:
        return max(1, round(self.download_bytes / 1_000_000))

    @property
    def size_label(self) -> str:
        mb = self.download_mb
        return f"{mb / 1000:.1f} GB" if mb >= 1000 else f"{mb} MB"


def _files(repo: str, revision: str, sizes: dict[str, int]) -> tuple[ModelFile, ...]:
    return tuple(ModelFile(repo, revision, name, size) for name, size in sizes.items())


_WHISPER_SMALL_FILES = {"tokenizer.json": 2203239, "vocabulary.txt": 459861}
_WHISPER_LARGE_FILES = {"preprocessor_config.json": 340, "vocabulary.json": 1068114}
_NLLB_SPM = ModelFile(
    "facebook/nllb-200-distilled-600M",
    "f8d333a098d19b4fd9a8b18f94170487ad3f821d",
    "sentencepiece.bpe.model",
    4852054,
)

WHISPER_TINY = ModelSpec(
    id="whisper-tiny",
    kind=SPEECH,
    family=WHISPER,
    label="Tiny",
    note="Fastest, least accurate",
    files=_files(
        "Systran/faster-whisper-tiny",
        "d90ca5fe260221311c53c58e660288d3deb8d356",
        {"config.json": 2249, "model.bin": 75538270, **_WHISPER_SMALL_FILES},
    ),
    license="MIT",
)
WHISPER_BASE = ModelSpec(
    id="whisper-base",
    kind=SPEECH,
    family=WHISPER,
    label="Base",
    note="Fast",
    files=_files(
        "Systran/faster-whisper-base",
        "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
        {"config.json": 2309, "model.bin": 145217532, **_WHISPER_SMALL_FILES},
    ),
    license="MIT",
)
WHISPER_SMALL = ModelSpec(
    id="whisper-small",
    kind=SPEECH,
    family=WHISPER,
    label="Small",
    note="Balanced speed and accuracy",
    files=_files(
        "Systran/faster-whisper-small",
        "536b0662742c02347bc0e980a01041f333bce120",
        {"config.json": 2370, "model.bin": 483546902, **_WHISPER_SMALL_FILES},
    ),
    license="MIT",
)
WHISPER_MEDIUM = ModelSpec(
    id="whisper-medium",
    kind=SPEECH,
    family=WHISPER,
    label="Medium",
    note="More accurate, needs a fast CPU",
    files=_files(
        "Systran/faster-whisper-medium",
        "08e178d48790749d25932bbc082711ddcfdfbc4f",
        {"config.json": 2257, "model.bin": 1527906378, **_WHISPER_SMALL_FILES},
    ),
    license="MIT",
)
WHISPER_TURBO = ModelSpec(
    id="whisper-large-v3-turbo",
    kind=SPEECH,
    family=WHISPER,
    label="Large v3 Turbo",
    note="Accurate and fairly fast; translates through the translation model",
    files=_files(
        "deepdml/faster-whisper-large-v3-turbo-ct2",
        "4df90f75321148c3a29a9e2351b7ddf8f5b115a8",
        {
            "config.json": 2263,
            "model.bin": 1617884929,
            "tokenizer.json": 2710337,
            **_WHISPER_LARGE_FILES,
        },
    ),
    license="MIT",
    translates=False,  # turbo was not trained for Whisper's translate task
)
WHISPER_LARGE = ModelSpec(
    id="whisper-large-v3",
    kind=SPEECH,
    family=WHISPER,
    label="Large v3",
    note="Most accurate; too slow for live use on most CPUs",
    files=_files(
        "Systran/faster-whisper-large-v3",
        "edaa852ec7e145841d8ffdb056a99866b5f0a478",
        {
            "config.json": 2394,
            "model.bin": 3087284237,
            "tokenizer.json": 2480617,
            **_WHISPER_LARGE_FILES,
        },
    ),
    license="MIT",
)

_PARAKEET_CODES = (
    "bg cs da de el en es et fi fr hr hu it lt lv mt nl pl pt ro ru sk sl sv uk"
)
PARAKEET_LANGUAGES = frozenset(_PARAKEET_CODES.split())
PARAKEET_V3 = ModelSpec(
    id="parakeet-tdt-0.6b-v3",
    kind=SPEECH,
    family=PARAKEET,
    label="Parakeet v3",
    note="NVIDIA's model: very fast and accurate, 25 European languages only",
    files=_files(
        "istupakov/parakeet-tdt-0.6b-v3-onnx",
        "12905fe4f1766394867ef901b8ef4673a1f4fe2b",
        {
            "config.json": 221,
            "vocab.txt": 93939,
            "decoder_joint-model.int8.onnx": 30045854,
            "encoder-model.int8.onnx": 636386400,
        },
    ),
    license="CC-BY-4.0",
    translates=False,  # transcribes only; translation goes through the MT model
    hears=PARAKEET_LANGUAGES,
    runtime="onnxruntime",
)

NLLB_600M = ModelSpec(
    id="nllb-200-600m",
    kind=TRANSLATION,
    family=NLLB,
    label="NLLB-200 600M",
    note="200 languages, good quality",
    files=_files(
        "mydubber-org/nllb-200-distilled-600M-ct2-int8",
        "9e63a771e9ec358ef812d2ea149d97e16d5f8cee",
        {
            "config.json": 233,
            "model.bin": 619704329,
            "sentencepiece.bpe.model": 4852054,
            "shared_vocabulary.json": 6177383,
        },
    ),
    license="CC-BY-NC-4.0 (non-commercial use only)",
)
NLLB_1_3B = ModelSpec(
    id="nllb-200-1.3b",
    kind=TRANSLATION,
    family=NLLB,
    label="NLLB-200 1.3B",
    note="200 languages, better quality, slower",
    files=_files(
        "OpenNMT/nllb-200-distilled-1.3B-ct2-int8",
        "70f572adafa4794890ce7826156a4209717855af",
        {
            "config.json": 1071,
            "model.bin": 1377755738,
            "shared_vocabulary.json": 5921176,
        },
    )
    + (_NLLB_SPM,),
    license="CC-BY-NC-4.0 (non-commercial use only)",
)
M2M100_418M = ModelSpec(
    id="m2m100-418m",
    kind=TRANSLATION,
    family=M2M100,
    label="M2M-100 418M",
    note="100 languages, permissive license",
    files=_files(
        "michaelfeil/ct2fast-m2m100_418M",
        "06bd83294674f3737eb929e501aa5beafaa229d8",
        {
            "config.json": 159,
            "model.bin": 969807284,
            "sentencepiece.bpe.model": 2423393,
            "shared_vocabulary.txt": 1159903,
        },
    ),
    license="MIT",
)

# Order is the order shown in Preferences.
SPEECH_MODELS = (
    WHISPER_TINY,
    WHISPER_BASE,
    WHISPER_SMALL,
    WHISPER_MEDIUM,
    WHISPER_TURBO,
    WHISPER_LARGE,
    PARAKEET_V3,
)
TRANSLATION_MODELS = (NLLB_600M, NLLB_1_3B, M2M100_418M)
MODELS = {spec.id: spec for spec in SPEECH_MODELS + TRANSLATION_MODELS}

DEFAULT_SPEECH = WHISPER_SMALL.id
DEFAULT_TRANSLATION = NLLB_600M.id


def get(model_id: str, kind: str) -> ModelSpec:
    """The model with this id, or the default for its kind."""
    spec = MODELS.get(model_id)
    if spec is not None and spec.kind == kind:
        return spec
    return MODELS[DEFAULT_SPEECH if kind == SPEECH else DEFAULT_TRANSLATION]


def missing_runtime(spec: ModelSpec) -> str:
    """Why this model can't run in this install, or "" if it can."""
    if spec.runtime and importlib.util.find_spec(spec.runtime) is None:
        return f"{spec.label} needs {spec.runtime}, which isn't installed"
    return ""


def needs_translation_model(
    speech: ModelSpec, target: str, source: str = "auto"
) -> bool:
    """Whisper translates into English by itself; anything else needs MT.

    Speech already in the target language (source == target) only needs
    transcribing.
    """
    if source == target:
        return False
    return target != "en" or not speech.translates


# ---------------------------------------------------------------- locations


def models_dir() -> Path:
    """$LILT_MODELS_DIR, else $XDG_DATA_HOME/lilt/models."""
    override = os.environ.get("LILT_MODELS_DIR")
    if override:
        return Path(override)
    return Path(GLib.get_user_data_dir()) / "lilt" / "models"


def model_path(spec: ModelSpec) -> Path:
    return models_dir() / spec.id


def is_installed(spec: ModelSpec) -> bool:
    root = model_path(spec)
    try:
        return all((root / f.name).stat().st_size == f.size for f in spec.files)
    except OSError:
        return False


def installed_models() -> list[ModelSpec]:
    return [spec for spec in MODELS.values() if is_installed(spec)]


def remove(spec: ModelSpec) -> None:
    shutil.rmtree(model_path(spec), ignore_errors=True)


def file_url(f: ModelFile) -> str:
    base = os.environ.get("LILT_MODEL_MIRROR", HUGGING_FACE).rstrip("/")
    return f"{base}/{f.repo}/resolve/{f.revision}/{f.name}"


def _staging_dir(spec: ModelSpec) -> Path:
    parent = models_dir()
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f".partial-{spec.id}-", dir=parent))


def _finish(spec: ModelSpec, staging: Path) -> None:
    for f in spec.files:
        size = (staging / f.name).stat().st_size
        if size != f.size:
            raise OSError(f"{f.name} is {size} bytes, expected {f.size}")
    dest = model_path(spec)
    if dest.exists():
        shutil.rmtree(dest)
    os.replace(staging, dest)


def remove_partial_downloads() -> None:
    """Delete staging folders left by downloads interrupted by quitting."""
    root = models_dir()
    if not root.is_dir():
        return
    for staging in root.glob(".partial-*"):
        if not any(
            staging.name.startswith(f".partial-{job}-") for job in Download._active
        ):
            shutil.rmtree(staging, ignore_errors=True)


# ---------------------------------------------------------------- downloads


class DownloadCancelled(Exception):
    pass


class Download:
    """Fetch and install a model on a worker thread.

    on_progress(fraction) and on_done(error_or_None) run on the GLib main
    loop. Only one download runs per model; later callers join it. A
    cancelled download reports the error "Cancelled".
    """

    _active: ClassVar[dict[str, Download]] = {}

    def __init__(self, spec: ModelSpec) -> None:
        self.spec = spec
        self.fraction = 0.0
        self._listeners: list[tuple[Callable | None, Callable | None]] = []
        self._cancel = threading.Event()
        self._last_pct = -1

    @classmethod
    def start(
        cls,
        spec: ModelSpec,
        on_progress: Callable[[float], None] | None = None,
        on_done: Callable[[str | None], None] | None = None,
    ) -> Download:
        job = cls._active.get(spec.id)
        if job is None:
            job = cls(spec)
            cls._active[spec.id] = job
            threading.Thread(
                target=job._run, daemon=True, name=f"download-{spec.id}"
            ).start()
        job.listen(on_progress, on_done)
        return job

    def listen(
        self,
        on_progress: Callable[[float], None] | None = None,
        on_done: Callable[[str | None], None] | None = None,
    ) -> None:
        self._listeners.append((on_progress, on_done))

    @classmethod
    def running(cls, spec: ModelSpec) -> Download | None:
        return cls._active.get(spec.id)

    def cancel(self) -> None:
        self._cancel.set()

    def _run(self) -> None:
        error = None
        staging = None
        try:
            staging = _staging_dir(self.spec)
            done = 0
            total = self.spec.download_bytes
            for f in self.spec.files:
                done = self._fetch(f, staging / f.name, done, total)
            _finish(self.spec, staging)
        except DownloadCancelled:
            error = "Cancelled"
        except Exception as exc:  # noqa: BLE001 — network, disk: report, don't crash
            error = str(exc) or exc.__class__.__name__
        finally:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
        GLib.idle_add(self._finish, error)

    def _fetch(self, f: ModelFile, dest: Path, done: int, total: int) -> int:
        request = urllib.request.Request(file_url(f), headers={"User-Agent": "Lilt"})
        with (
            urllib.request.urlopen(request, timeout=30) as response,
            open(dest, "wb") as out,
        ):
            while chunk := response.read(1 << 20):
                if self._cancel.is_set():
                    raise DownloadCancelled
                out.write(chunk)
                done += len(chunk)
                self._report(done, total)
        return done

    def _report(self, done: int, total: int) -> None:
        pct = int(100 * done / total) if total else 0
        if pct != self._last_pct:
            self._last_pct = pct
            self.fraction = min(1.0, done / total) if total else 0.0
            GLib.idle_add(self._emit_progress, self.fraction)

    def _emit_progress(self, fraction: float) -> bool:
        for on_progress, _ in list(self._listeners):
            if on_progress:
                on_progress(fraction)
        return GLib.SOURCE_REMOVE

    def _finish(self, error: str | None) -> bool:
        Download._active.pop(self.spec.id, None)
        for _, on_done in list(self._listeners):
            if on_done:
                on_done(error)
        return GLib.SOURCE_REMOVE
