"""经笔记页接口验证板名和手填说法。只用内存库、合成帧和 OCR 文字框。"""

import os
import unittest
from unittest.mock import patch

import django
from PIL import Image

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")
django.setup()

from django.test import Client

from notes import ballots, board_reader, capture, db, frames, number, phases, service
from notes.local_ocr import TextBox


MIRROR = "镜隐迷踪"
MERCHANT = "奇迹商人"
CHECK = dict(kind="mirror", speaker=3, night=1, target=6, role="女巫")


class BoardFlowTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        self.enterContext(patch.object(capture, "_session", None))
        begin = self.enterContext(patch.object(capture, "begin", side_effect=AssertionError))
        self.addCleanup(begin.assert_not_called)
        self.enterContext(patch.object(number, "_tesseract", return_value="mock"))
        self.enterContext(patch.object(frames, "capture_frame",
                                       side_effect=lambda: Image.new("RGB", (720, 1280))))
        self.enterContext(patch.object(phases, "recognize_text", return_value=()))
        self.enterContext(patch.object(ballots, "recognize_text", return_value=()))
        self.ocr = self.enterContext(patch.object(board_reader, "recognize_text"))
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        page = self.client.get("/notes/")
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="board-tab"', page.content.decode())
        self.request = 0
        self.new_game()

    def post(self, endpoint, op, status=200, **data):
        response = self.client.post(
            f"/notes/{endpoint}/", dict(data, op=op), content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        self.assertEqual(response.status_code, status, response.content[:200])
        return response.json()

    def action(self, op, **data):
        self.request += 1
        if op != "new_game":
            data["game_id"] = self.gid
        return self.post("action", op, request_id=str(self.request), **data)

    def new_game(self):
        self.gid = self.action("new_game", my_seat=4)["game_id"]
        self.token = self.post("vision", "number", game_id=self.gid)["token"]

    def state(self):
        return self.client.get("/notes/state/", {"game_id": self.gid}).json()

    def export(self, gid):
        response = self.client.get("/notes/export/", {"game_id": gid})
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def confirm(self, label, source="auto"):
        self.ocr.return_value = (TextBox("12人", 30, 18, 105, 58, .98),
                                 TextBox(label, 107, 18, 320, 58, .95))
        for expected in ("unknown", source):
            result = self.post("vision", "inspect", game_id=self.gid, token=self.token)
            self.assertEqual(result["warning"], "")
            state = self.state()
            self.assertEqual(state["board"]["source"], expected)
            self.assertEqual(state["board"]["name"], label if expected == "auto" else None)
            self.assertEqual(state["claims"], [])

    def test_mirror_correction_and_new_merchant_game(self):
        self.confirm(MIRROR)
        self.action("add_claim", board=MIRROR, claim=CHECK)
        record, = self.state()["claims"]
        self.action("edit_claim", board=MIRROR, id=record["id"], rev=record["rev"],
                    claim=dict(CHECK, target=7))
        state = self.state()
        self.assertEqual(state["claims"][0]["history"][0]["claim"], CHECK)
        self.assertEqual([p["seat"] for p in state["players"] if record["id"] in p["claim_ids"]],
                         [3, 7])
        self.action("stop")
        old = self.gid
        text = self.export(old)
        for word in ("板名：镜隐迷踪", "查验7号为女巫", "修订与撤回历史", "查验6号为女巫"):
            self.assertIn(word, text)

        self.new_game()
        self.confirm(MERCHANT)
        gift = dict(kind="gift", speaker=8, merchant=1, lucky=8, night=2, skill="查验",
                    usage="已用", use_night=3, target=12, result="狼人")
        self.action("add_claim", board=MERCHANT, claim=gift)
        state = self.state()
        current, = state["claims"]
        self.assertEqual(current["claim"], gift)
        self.assertEqual([p["seat"] for p in state["players"] if current["id"] in p["claim_ids"]],
                         [1, 8, 12])
        fresh = self.export(self.gid)
        for word in ("板名：奇迹商人", "商人1号 → 幸运儿8号", "第3夜使用", "12号", "报查验结果为狼人"):
            self.assertIn(word, fresh)
        self.assertNotIn("查验7号为女巫", fresh)
        self.assertEqual(self.export(old), text)

    def test_unsupported_manual_override_and_restore(self):
        self.confirm("狼王摄梦人", "unsupported")
        self.assertIn("板名：暂不支持", self.export(self.gid))
        self.action("add_claim", board=MIRROR, claim=CHECK, status=409)
        self.action("set_board", name=MIRROR)
        self.assertEqual(self.state()["board"]["source"], "manual")
        self.action("add_claim", board=MIRROR, claim=CHECK)
        self.assertIn("查验6号为女巫", self.export(self.gid))
        self.action("set_board", name=None)
        self.confirm(MERCHANT)
        self.assertNotIn("查验6号为女巫", self.export(self.gid))
