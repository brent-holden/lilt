import unittest
from unittest.mock import patch

from lilt.audio import AudioError, resolve_input_device


class ResolveInputDeviceTests(unittest.TestCase):
    @patch("lilt.audio._pactl")
    def test_system_audio_uses_default_sink_monitor(self, pactl) -> None:
        pactl.side_effect = [
            "alsa_output.usb-example.analog-stereo",
            "59\talsa_output.usb-example.analog-stereo.monitor\tPipeWire\ts16le",
        ]
        self.assertEqual(
            resolve_input_device("system"),
            "alsa_output.usb-example.analog-stereo.monitor",
        )

    @patch("lilt.audio._pactl")
    def test_microphone_uses_default_source(self, pactl) -> None:
        pactl.return_value = "alsa_input.usb-example.mono-fallback"
        self.assertEqual(
            resolve_input_device("microphone"),
            "alsa_input.usb-example.mono-fallback",
        )

    @patch("lilt.audio._pactl")
    def test_missing_monitor_is_an_error(self, pactl) -> None:
        pactl.side_effect = ["some-sink", "84\tsome-other-source\tPipeWire\ts16le"]
        with self.assertRaises(AudioError):
            resolve_input_device("system")


if __name__ == "__main__":
    unittest.main()
