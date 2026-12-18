"""第三阶段跨模块回归。仅模拟取帧、OCR、时钟、音频设备及识别引擎。"""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import django
from PIL import Image

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")
django.setup()

from django.test import Client

from notes import ballots, capture, db, frames, number, phases, service
from notes.test_ballots import _box, _notice, _overview, _RESULT, _TABS
from notes.test_number import _frame


class StageThreeTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, NOTES_DB=str(Path(temp) / "isolated.sqlite3")))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        self.enterContext(patch.object(capture, "_session", None))
        self.begin = self.enterContext(patch.object(capture, "begin", side_effect=AssertionError))
        self.enterContext(patch.object(capture, "release_game"))
        self.enterContext(patch.object(capture, "wait_flush", return_value=True))
        self.clock = self.enterContext(patch.object(db, "now_ms", return_value=1700000000000))
        self.enterContext(patch.object(number, "monotonic", side_effect=lambda: db.now_ms() / 1000))
        self.enterContext(patch.object(number, "_tesseract", return_value="mock"))
        self.seat = self.enterContext(patch.object(number, "_recognize"))
        self.fast = self.enterContext(patch.object(frames, "capture_number_frame"))
        self.full = self.enterContext(patch.object(frames, "capture_frame"))
        self.header = self.enterContext(patch.object(phases, "recognize_text"))
        self.words = self.enterContext(patch.object(ballots, "recognize_text"))
        self.digits = self.enterContext(patch.object(ballots, "recognize_digits"))

        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        page = self.client.get("/notes/")
        self.assertEqual(page.status_code, 200)
        for tab in ("timeline", "votes", "players"):
            self.assertIn(f'data-view="{tab}"', page.content.decode())
        self.seq = self.request = 0
        self.gid = self.action("new_game", my_seat=4)["game_id"]
        self.token = self.post("vision", "number", game_id=self.gid)["token"]
        self.fast.assert_not_called()
        self.full.assert_not_called()

    def post(self, endpoint, op, status=200, **values):
        response = self.client.post(
            f"/notes/{endpoint}/", dict(values, op=op), content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        self.assertEqual(response.status_code, status, response.content[:160])
        self.assertEqual(response.json()["ok"], status == 200)
        return response.json()

    def action(self, op, **values):
        self.request += 1
        if op != "new_game":
            values["game_id"] = self.gid
        return self.post("action", op, request_id=str(self.request), **values)

    def state(self):
        return self.client.get("/notes/state/", {"game_id": self.gid}).json()

    def export(self):
        response = self.client.get("/notes/export/", {"game_id": self.gid})
        self.assertEqual(response.status_code, 200)
        self.assertIn(f'notes-{self.gid}.md', response["Content-Disposition"])
        return response.content.decode()

    def check(self, day, number, phase):
        game = self.state()["game"]
        self.assertEqual((game["day"], game["round"], game["phase"]), (day, number, phase))

    def speech(self, seat, **kind):
        self.seat.return_value = seat
        for expected in (None, seat):
            self.seq += 1
            self.clock.return_value += 250
            self.fast.return_value = _frame(str(seat), **kind)
            result = self.post("vision", "tick", game_id=self.gid, token=self.token, seq=self.seq)
            self.assertEqual((result["seat"], result["warning"]), (expected, ""))

    def inspect(self, image, heading="", banner="", words=(), digits=()):
        self.clock.return_value += 400
        self.full.return_value = image
        self.header.side_effect = [(_box(heading, 137, 103),) if heading else (),
                                   (_box(banner, 520, 52),) if banner else ()]
        self.words.return_value = words
        self.digits.side_effect = digits
        result = self.post("vision", "inspect", game_id=self.gid, token=self.token)
        self.assertEqual(result["warning"], "")

    def confirm(self, heading, banner):
        for _ in range(2):
            self.inspect(Image.new("RGB", (1440, 2560)), heading, banner)

    def test_speeches_votes_revote_history_and_profiles_without_recording(self):
        self.speech(8, election=True)
        self.check(1, 1, "election")
        self.confirm("第1天", "投票中…12秒")
        self.check(1, 1, "sheriff_vote")
        self.inspect(_notice(rows=((10, 2, 4),)), words=(
            _box("上警投票：【10号】票数最多！", 315, 140),
            _box("查看详情", 650, 140), _box("当选", 154, 215)), digits=(10, 2, 4))
        self.assertEqual([(v["voter"], v["target"], v["source"]) for v in self.state()["votes"]],
                         [(2, 10, "announcement"), (4, 10, "announcement")])
        details = (*_TABS, _RESULT)
        self.inspect(_overview(320), words=details)
        self.assertEqual(len(self.state()["votes"]), 12)
        self.speech(3)
        self.check(1, 1, "day")
        self.confirm("第1天", "放逐投票中")
        self.check(1, 1, "exile_vote")
        self.inspect(_overview(600), words=(*details, _box("平票", 600, 196)))
        self.speech(3)
        self.check(1, 2, "day")
        self.confirm("第1天", "投票中")
        self.check(1, 2, "exile_vote")
        self.inspect(_overview(600, second=(None, (3, 9))),
                     words=(*details, _box("第2轮", 600, 196), _box("弃票", 130, 770)))
        self.speech(7, elimination=True)
        self.check(1, 2, "last_words")
        self.confirm("第2晚", "")
        self.check(2, 1, "night")

        # 重新打开昨天的详情，不能覆盖当前阶段，也不能清掉已见的平票标记。
        self.inspect(_overview(600), words=details)
        self.check(2, 1, "night")
        state = self.state()
        self.begin.assert_not_called()
        self.assertFalse(state["game"]["consent"])
        self.assertEqual(state["segments"], [])
        self.assertEqual(len(state["players"]), 12)
        self.assertEqual(len(state["votes"]), 32)
        self.assertEqual(state["pending_ballots"], [])
        self.assertEqual([(e["seat"], e["phase"], e["round"]) for e in state["timeline"]],
                         [(8, "election", 1), (3, "day", 1), (3, "day", 2), (7, "last_words", 2)])
        player = state["players"][2]
        self.assertEqual([(r["channel"], r["duration_ms"]) for r in player["speeches"]],
                         [("observation", 800), ("observation", 800)])
        self.assertEqual([(v["kind"], v["round"], v["target"], v["tied"]) for v in player["cast"]],
                         [("sheriff_vote", 1, 7, False), ("exile_vote", 1, 7, True),
                          ("exile_vote", 2, 0, False)])
        self.assertEqual(len(state["players"][6]["received"]), 12)
        text = self.export()
        for item in ("玩家档案", "仅观察", "第1天 放逐票 第1轮 平票", "第2轮（重投） 弃票", "收到3号的票"):
            self.assertIn(item, text)

    def test_notice_review_and_manual_vote_survive_replay(self):
        self.confirm("第2天", "等待行动")
        for _ in range(2):
            self.inspect(_notice(), words=(_box("放逐", 154, 215),), digits=(11, 3, 4))
        pending, = self.state()["pending_ballots"]
        self.assertIsNone(pending["day"])
        self.assertEqual(self.state()["votes"], [])
        self.assertIn("3号→11号", self.export())
        self.action("resolve_ballot", pending_id=pending["id"], decision="accept", day=1, round=2)
        self.action("set_vote", day=1, round=2, kind="exile_vote", voter=3, target=5)
        self.inspect(_overview(600), words=(*_TABS, _RESULT, _box("第2轮", 600, 196)))
        self.check(2, 1, "waiting")
        state = self.state()
        vote, = state["players"][2]["cast"]
        self.assertEqual((vote["source"], vote["target"], vote["round"]), ("manual", 5, 2))
        self.assertEqual(state["players"][4]["received"], [vote])
        self.assertTrue(state["pending_ballots"])
        for item in state["pending_ballots"]:
            self.action("resolve_ballot", pending_id=item["id"], decision="dismiss")
        self.inspect(_overview(600), words=(*_TABS, _RESULT, _box("第2轮", 600, 196)))
        self.assertEqual(self.state()["pending_ballots"], [])
        self.assertIn("第1天 放逐票 第2轮（重投） 投给5号", self.export())

    def test_simulated_transcription_manual_edit_export_and_new_game(self):
        self.speech(7)
        self.action("start", consent=False, status=400)
        self.begin.assert_not_called()
        self.begin.side_effect = capture.Session  # 不启动线程、子进程或音频设备。
        self.action("start", consent=True)
        self.clock.return_value += 750
        capture.publish(capture.current(), [
            {"source": "game", "final": True, "text": "模拟游戏终稿"},
            {"source": "mic", "final": True, "text": "模拟串音"},
        ])
        self.action("select", seat=4)
        capture.publish(capture.current(), [
            {"source": "mic", "final": True, "text": "模拟本人发言"},
        ])
        self.action("pause")
        state = self.state()
        self.assertNotIn("模拟串音", str(state))
        self.assertEqual(len(state["segments"]), 3)
        self.assertEqual(len(state["timeline"]), 1)
        game, = state["players"][6]["speeches"]
        self.assertEqual((game["phase"], game["channel"], game["duration_ms"]), ("day", "game", 750))
        mic, = (item for item in state["players"][3]["speeches"] if item["channel"] == "mic")
        self.assertEqual((mic["channel"], mic["text"]), ("mic", "模拟本人发言"))
        self.action("edit", segment_id=mic["id"], seat=8, status=400)
        self.action("edit", segment_id=game["id"], text="更正后的发言", note="核对第七座")
        self.action("set_context", day=2, round=1, phase="last_words")
        self.check(2, 1, "last_words")
        self.action("stop")
        text = self.export()
        self.assertEqual(text.count("更正后的发言"), 1)
        self.assertNotIn("模拟游戏终稿", text)
        for item in ("第1天 第1轮 警下", "手记：核对第七座", "4号（我）", f'(#segment-{game["id"]})'):
            self.assertIn(item, text)
        self.action("new_game", my_seat=1)
        self.post("vision", "inspect", status=409, game_id=self.gid, token=self.token)
        fresh = self.client.get("/notes/state/").json()
        for field in ("votes", "pending_ballots", "segments", "timeline"):
            self.assertEqual(fresh[field], [])
        self.assertEqual(self.export(), text)
