"""从页面使用的 HTTP 接口验证视觉选座，只用内存库和合成画面。"""

import os
import unittest
from collections import Counter
from unittest.mock import patch

import django
from PIL import Image, ImageDraw

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")
django.setup()

from django.test import Client

from notes import capture, db, frames, service

# 左右交错编号，右边的音量条与左边镜像。熄灭时仍有灰色底图。
_CENTERS = [(x, y) for y in range(100, 701, 120) for x in (60, 340)]


def _meters(*lit, dx=0):
    image = Image.new("RGB", (400, 800), "#192338")
    draw = ImageDraw.Draw(image)
    for seat, (x, y) in enumerate(_CENTERS, 1):
        color = "#ffdc55" if seat in lit else "#344154"
        for offset, height in [(-6, 3), (0, 6), (6, 9)]:
            cx = x + dx + (offset if x < 200 else -offset)
            draw.rectangle((cx - 2, y - height, cx + 2, y + height), fill=color)
    return image


class VisionFlowTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        self.read = self.enterContext(patch.object(frames, "capture_frame"))
        self.begin = self.enterContext(patch.object(capture, "begin", side_effect=AssertionError))
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        self.client.get("/notes/")

    def post(self, endpoint, op, status=200, **fields):
        result = self.client.post(
            f"/notes/{endpoint}/", dict(fields, op=op), content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        self.assertEqual(result.status_code, status, result.content[:150])
        self.assertEqual(result.json()["ok"], status == 200)
        return result.json()

    def check_seat(self, seat):
        state = self.client.get("/notes/state/").json()
        self.assertEqual(state["game"]["selected_seat"], seat)
        self.assertEqual(state["game"]["status"], "idle")
        self.assertFalse(state["game"]["consent"])
        self.assertEqual(state["segments"], [])

    def test_visual_only(self):
        gid = self.post("action", "new_game", request_id="open", my_seat=4)["game_id"]
        self.read.return_value = _meters(7)
        preview = self.post("vision", "preview", game_id=gid)
        self.assertTrue(preview["image"].startswith("data:image/png;base64,"))
        token = self.post("vision", "calibrate", game_id=gid, token=preview["token"],
                          active=7, points=[[x / 400, y / 800] for x, y in _CENTERS], size=0.05)["token"]
        self.check_seat(None)

        cases = []
        for seat in range(1, 13):
            cases.extend([((seat,), None, "待确认"), ((seat,), seat, "命中")])
        cases.extend([
            ((5,), None, "误闪拒识"), ((12,), None, "待确认"), ((12,), 12, "命中"),
            ((3, 12), None, "多亮拒识"), ((3, 12), None, "多亮拒识"),
            ((3,), None, "待确认"), ((3,), 3, "命中"), ((), None, "全暗拒识"),
        ])
        passed, totals = Counter(), Counter()
        for seq, (lit, expected, kind) in enumerate(cases, 1):
            totals[kind] += 1
            with self.subTest(seq=seq, lit=lit, kind=kind):
                self.read.return_value = _meters(*lit, dx=1 if seq % 2 else -1)
                tick = self.post("vision", "tick", game_id=gid, token=token, seq=seq)
                self.assertEqual((tick["seq"], tick["seat"], tick["warning"]), (seq, expected, ""))
                self.check_seat(expected)
                passed[kind] += 1
        print("合成帧（不代表真机）", "，".join(f"{k} {passed[k]}/{n}" for k, n in totals.items()))

        self.post("action", "select", game_id=gid, request_id="manual", seat=11)
        self.post("vision", "tick", 409, game_id=gid, token=token, seq=len(cases) + 1)
        self.check_seat(11)
        token = self.post("vision", "reuse", game_id=gid, token=token)["token"]
        for seq, expected in [(1, None), (2, 8)]:
            self.read.return_value = _meters(8)
            self.post("vision", "tick", game_id=gid, token=token, seq=seq)
            self.check_seat(expected)
        self.post("vision", "disable", game_id=gid, token=token)
        self.post("vision", "tick", 409, game_id=gid, token=token, seq=3)
        self.post("vision", "reuse", 409, game_id=gid, token=token)
        self.check_seat(8)
        self.assertEqual(self.read.call_count, 1 + len(cases) + 2)
        self.begin.assert_not_called()
