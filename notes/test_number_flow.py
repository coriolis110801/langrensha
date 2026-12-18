"""页面接口 + 合成画面 + 本机 Tesseract。禁止启动音频或连接设备。"""

import os
import subprocess
import unittest
from unittest.mock import patch

import django
from PIL import Image

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")
django.setup()

from django.test import Client

from notes import capture, db, frames, number, service
from notes.test_number import _frame


class NumberFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            exe = number._tesseract()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        langs = subprocess.run([exe, "--list-langs"], capture_output=True, check=True, timeout=3)
        if b"eng" not in langs.stdout.splitlines():
            raise unittest.SkipTest("缺少 Tesseract 英文语言包 eng")

    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        full = self.enterContext(patch.object(frames, "capture_frame", side_effect=AssertionError))
        self.addCleanup(full.assert_not_called)
        self.read = self.enterContext(patch.object(frames, "capture_number_frame"))
        begin = self.enterContext(patch.object(capture, "begin", side_effect=AssertionError))
        self.addCleanup(begin.assert_not_called)
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        page = self.client.get("/notes/")
        self.assertIn('id="vision-number"', page.content.decode())
        self.gid = self.post("action", "new_game", request_id="open", my_seat=4)["game_id"]
        opened = self.post("vision", "number", game_id=self.gid)
        self.assertNotIn("image", opened)
        self.token = opened["token"]
        self.read.assert_not_called()
        self.check_seat(None)

    def post(self, endpoint, op, status=200, **fields):
        response = self.client.post(
            f"/notes/{endpoint}/", dict(fields, op=op), content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        self.assertEqual(response.status_code, status, response.content[:150])
        self.assertEqual(response.json()["ok"], status == 200)
        return response.json()

    def check_seat(self, expected):
        state = self.client.get("/notes/state/").json()
        self.assertEqual(state["game"]["selected_seat"], expected)
        self.assertEqual(state["game"]["status"], "idle")
        self.assertFalse(state["game"]["consent"])
        self.assertEqual(state["segments"], [])

    def tick(self, seq, image, expected):
        frame = Image.new("RGB", image.size)
        frame.paste(image.crop((0, 1536, 1440, 1586)), (0, 1536))
        self.read.return_value = frame
        result = self.post("vision", "tick", game_id=self.gid, token=self.token, seq=seq)
        self.assertEqual((result["seq"], result["seat"], result["score"], result["warning"]),
                         (seq, expected, None, ""))
        self.check_seat(expected)

    def check_switches(self, election):
        for seq, seat in enumerate((11, 11, 10, 10, 9, 9), 1):
            self.tick(seq, _frame(str(seat), election=election), seat if seq % 2 == 0 else None)
        self.tick(7, Image.new("RGB", (1440, 2560)), None)
        self.tick(8, _frame("9", election=election), None)
        self.tick(9, _frame("9", election=election), 9)

    def test_regular_speech(self):
        self.check_switches(election=False)

    def test_election_speech(self):
        self.check_switches(election=True)

    def test_manual_override_reuse_and_disable(self):
        self.tick(1, _frame("11"), None)

        def manual_during_read():
            self.post("action", "select", game_id=self.gid, request_id="manual", seat=5)
            return _frame("11")

        self.read.side_effect = manual_during_read
        self.post("vision", "tick", 409, game_id=self.gid, token=self.token, seq=2)
        self.read.side_effect = None
        self.post("vision", "tick", 409, game_id=self.gid, token=self.token, seq=3)
        self.check_seat(5)
        self.token = self.post("vision", "reuse", game_id=self.gid, token=self.token)["token"]
        self.tick(1, _frame("11"), None)
        self.tick(2, _frame("11"), 11)
        self.post("vision", "disable", game_id=self.gid, token=self.token)
        self.post("vision", "tick", 409, game_id=self.gid, token=self.token, seq=3)
        self.post("vision", "reuse", 409, game_id=self.gid, token=self.token)
        self.assertEqual(self.read.call_count, 4)
        self.check_seat(11)
