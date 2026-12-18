"""全部命令均为模拟，图像在内存中合成。"""

import json
import os
import subprocess
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from notes.frames import FrameError, capture_frame

_RUNNING = {"state": "running", "adb_port": 16384}
_SERIAL = "127.0.0.1:16384"
_CONNECTED = b"connected to 127.0.0.1:16384\n"
_FOCUS = b"    mCurrentFocus=Window{f4eb939 u0 com.netease.lrs/com.netease.lrs.AppActivity}\r\n"


def _info(*instances):
    return json.dumps({"return": {"results": instances}}).encode()


def _image(size=(6, 10), fmt="PNG"):
    stream = BytesIO()
    Image.new("RGBA", size, (20, 30, 40, 255)).save(stream, fmt)
    return stream.getvalue()


class FrameTests(unittest.TestCase):
    def setUp(self):
        self.run = self.enterContext(patch("notes.frames.subprocess.run"))
        self.outputs = [_info({"state": "stopped"}, _RUNNING), _CONNECTED, _FOCUS, _image(), _FOCUS]

    def capture(self):
        self.run.reset_mock()
        self.run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=value) if isinstance(value, bytes) else value
            for value in self.outputs
        ]
        return capture_frame()

    def test_rgb_and_local_commands(self):
        with patch.dict(os.environ, ADB_SERVER_SOCKET="tcp:example.org:5037"):
            frame = self.capture()
        self.assertEqual((frame.mode, frame.size, frame.getpixel((0, 0))), ("RGB", (6, 10), (20, 30, 40)))
        base = "/Applications/MuMuPlayer.app/Contents/MacOS"
        adb = f"{base}/MuMuEmulator.app/Contents/MacOS/tools/adb"
        focus = (adb, "-s", _SERIAL, "shell", "dumpsys", "window")
        self.assertEqual([call.args[0] for call in self.run.call_args_list], [
            (f"{base}/mumutool", "info", "all"),
            (adb, "connect", _SERIAL),
            focus,
            (adb, "-s", _SERIAL, "exec-out", "screencap", "-p"),
            focus,
        ])
        for call in self.run.call_args_list:
            self.assertNotIn("ADB_SERVER_SOCKET", call.kwargs["env"])
            self.assertTrue(call.kwargs["check"])
            self.assertGreater(call.kwargs["timeout"], 0)
            self.assertFalse(call.kwargs.get("shell"))

    def test_already_connected(self):
        self.outputs[1] = b"already " + _CONNECTED
        self.assertEqual(self.capture().mode, "RGB")

    def test_bad_or_ambiguous_instance_never_connects(self):
        for data in (b"?", b"{}", b"null", _info(), _info(_RUNNING, _RUNNING), _info(_RUNNING, {})):
            with self.subTest(data=data), self.assertRaises(FrameError):
                self.outputs[0] = data
                self.capture()
            self.assertEqual(self.run.call_count, 1)
        for port in (None, True, 22, -1, 65536, 16384.0, "192.0.2.1:5555"):
            with self.subTest(port=port), self.assertRaisesRegex(FrameError, "端口"):
                self.outputs[0] = _info(dict(_RUNNING, adb_port=port))
                self.capture()
            self.assertEqual(self.run.call_count, 1)

    def test_connect_failure_with_zero_exit(self):
        self.outputs[1] = b"failed to connect"
        with self.assertRaisesRegex(FrameError, "连接"):
            self.capture()
        self.assertEqual(self.run.call_count, 2)

    def test_focus_required_before_and_after(self):
        for focus in (b"", b"mCurrentFocus=null", _FOCUS * 2, _FOCUS.replace(b"lrs/", b"lrs.fake/")):
            with self.subTest(focus=focus), self.assertRaisesRegex(FrameError, "前台"):
                self.outputs[2] = focus
                self.capture()
            self.assertEqual(self.run.call_count, 3)
        self.outputs[2] = _FOCUS
        for focus in (b"mCurrentFocus=null", _FOCUS.replace(b"f4eb939", b"abc")):
            with self.subTest(focus=focus), self.assertRaisesRegex(FrameError, "前台"):
                self.outputs[4] = focus
                self.capture()
            self.assertEqual(self.run.call_count, 5)

    def test_invalid_image(self):
        png = _image()
        damaged = png[:-13] + bytes([png[-13] ^ 1]) + png[-12:]
        for data in (b"", png[:-1], damaged, _image(fmt="BMP"), _image((6, 6)), _image((10, 6))):
            with self.subTest(length=len(data)), self.assertRaises(FrameError):
                self.outputs[3] = data
                self.capture()

    def test_command_failures_are_sanitized(self):
        for exc in (FileNotFoundError("private"), subprocess.TimeoutExpired("private", 3),
                    subprocess.CalledProcessError(1, "private")):
            with self.subTest(exc=exc), self.assertRaises(FrameError) as caught:
                self.outputs[3] = exc
                self.capture()
            self.assertNotIn("private", str(caught.exception))
