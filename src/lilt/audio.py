"""PipeWire/PulseAudio capture through GStreamer."""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2
CALLBACK_BYTES = SAMPLE_RATE * BYTES_PER_SAMPLE // 2  # half a second


class AudioError(RuntimeError):
    """An error that can be shown to the user."""


def _pactl(*args: str) -> str:
    if shutil.which("pactl") is None:
        raise AudioError(
            "The pactl command is required to find the default audio device."
        )
    try:
        result = subprocess.run(
            ["pactl", *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() or str(exc)
        raise AudioError(f"Could not query PipeWire audio devices: {detail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AudioError("Timed out while querying PipeWire audio devices.") from exc
    return result.stdout.strip()


def resolve_input_device(mode: str) -> str | None:
    """Resolve a friendly input mode to a PulseAudio/PipeWire source name."""
    if mode == "microphone":
        return _pactl("get-default-source") or None

    if mode == "system":
        sink = _pactl("get-default-sink")
        if not sink:
            raise AudioError("No default output device is available.")
        monitor = f"{sink}.monitor"
        source_lines = _pactl("list", "short", "sources").splitlines()
        source_names = {
            parts[1] for line in source_lines if len(parts := line.split("\t")) > 1
        }
        if source_names and monitor not in source_names:
            raise AudioError(
                "The default output does not expose a monitor source. "
                "Try the microphone input instead."
            )
        return monitor

    raise ValueError(f"Unknown input mode: {mode}")


class AudioCapture:
    """Capture mono 16 kHz audio and deliver half-second PCM chunks."""

    def __init__(
        self,
        mode: str,
        on_audio: Callable[[bytes], None],
        on_error: Callable[[str], None],
    ) -> None:
        self.mode = mode
        self.on_audio = on_audio
        self.on_error = on_error
        self.pipeline: Gst.Pipeline | None = None
        self.bus: Gst.Bus | None = None
        self._pending = bytearray()
        self._running = False
        self._failed = False

    def start(self) -> None:
        Gst.init(None)
        device = resolve_input_device(self.mode)

        pipeline = Gst.Pipeline.new("lilt-capture")
        source = Gst.ElementFactory.make("pulsesrc", "source")
        convert = Gst.ElementFactory.make("audioconvert", "convert")
        resample = Gst.ElementFactory.make("audioresample", "resample")
        capsfilter = Gst.ElementFactory.make("capsfilter", "caps")
        sink = Gst.ElementFactory.make("appsink", "sink")

        if not all((pipeline, source, convert, resample, capsfilter, sink)):
            raise AudioError("Required GStreamer audio elements are not installed.")

        source.set_property("client-name", "Lilt")
        if device:
            source.set_property("device", device)

        caps = Gst.Caps.from_string(
            "audio/x-raw,format=S16LE,rate=16000,channels=1,layout=interleaved"
        )
        capsfilter.set_property("caps", caps)
        sink.set_property("caps", caps)
        sink.set_property("emit-signals", True)
        sink.set_property("sync", False)
        sink.set_property("max-buffers", 4)
        sink.set_property("drop", True)
        sink.connect("new-sample", self._on_new_sample)

        for element in (source, convert, resample, capsfilter, sink):
            pipeline.add(element)

        if not (
            source.link(convert)
            and convert.link(resample)
            and resample.link(capsfilter)
            and capsfilter.link(sink)
        ):
            pipeline.set_state(Gst.State.NULL)
            raise AudioError("Could not construct the audio capture pipeline.")

        self.bus = pipeline.get_bus()
        self.bus.add_signal_watch()
        self.bus.connect("message::error", self._on_bus_error)
        self.pipeline = pipeline
        self._running = True
        self._failed = False
        self._pending.clear()

        result = pipeline.set_state(Gst.State.PLAYING)
        if result == Gst.StateChangeReturn.FAILURE:
            self.stop()
            raise AudioError("GStreamer could not start the selected audio input.")

    def _on_new_sample(self, sink: Gst.Element) -> Gst.FlowReturn:
        if not self._running:
            return Gst.FlowReturn.OK

        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.ERROR

        buffer = sample.get_buffer()
        success, map_info = buffer.map(Gst.MapFlags.READ)
        if not success:
            return Gst.FlowReturn.ERROR

        try:
            self._pending.extend(map_info.data)
        finally:
            buffer.unmap(map_info)

        while len(self._pending) >= CALLBACK_BYTES:
            chunk = bytes(self._pending[:CALLBACK_BYTES])
            del self._pending[:CALLBACK_BYTES]
            try:
                self.on_audio(chunk)
            except Exception as exc:  # noqa: BLE001 — keep the streaming thread alive.
                print(f"Audio callback failed: {exc}", file=sys.stderr)

        return Gst.FlowReturn.OK

    def _on_bus_error(self, _bus: Gst.Bus, message: Gst.Message) -> None:
        error, debug = message.parse_error()
        if debug:
            print(f"GStreamer debug: {debug}", file=sys.stderr)
        self._report_error(error.message)

    def _report_error(self, message: str) -> None:
        if self._failed:
            return
        self._failed = True
        GLib.idle_add(self.on_error, f"Audio capture failed: {message}")

    def stop(self) -> None:
        self._running = False
        self._pending.clear()
        if self.bus is not None:
            self.bus.remove_signal_watch()
            self.bus = None
        if self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
