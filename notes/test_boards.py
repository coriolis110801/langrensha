"""模拟完整帧和读数，不启动采集或访问真实笔记。"""

import json
import os
import unittest
from unittest.mock import patch

from PIL import Image

from notes import board_reader, boards, db, frames, phases, service


EMPTY = {"name": None, "source": "unknown", "roles": {}, "tips": []}


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        self.enterContext(patch("notes.number._tesseract", return_value="mock"))
        self.full = self.enterContext(patch.object(
            frames, "capture_frame", side_effect=lambda: Image.new("RGB", (9, 16))))
        self.phase = self.enterContext(patch.object(
            phases, "read_phase", return_value=phases.PhaseReading(None, None)))
        self.enterContext(patch("notes.ballots.read_ballots", return_value=()))
        self.reader = self.enterContext(patch.object(board_reader, "read_board"))
        self.req = 0
        self.gid = None

    def action(self, op="set_board", status=200, **payload):
        self.req += 1
        payload.setdefault("request_id", str(self.req))
        if op != "new_game":
            payload.setdefault("game_id", self.gid)
        code, body = service.handle(dict(payload, op=op))
        self.assertEqual(code, status, body)
        return json.loads(body)

    def start(self):
        self.gid = self.action("new_game", my_seat=4)["game_id"]
        self.token = service.speaker.handle(dict(op="number", game_id=self.gid))["token"]

    def inspect(self, reading):
        self.reader.return_value = reading
        return service.speaker.handle(dict(op="inspect", game_id=self.gid, token=self.token))

    def board(self):
        return json.loads(service.state(self.gid))["board"]

    def test_defaults_migration_and_game_scope(self):
        self.assertEqual(self.board(), EMPTY)
        self.start()
        old = self.gid
        with db.lock:
            conn = db.connect()
            conn.execute("DROP TABLE game_boards")
            db._schema(conn)
            db._schema(conn)
            self.assertEqual(boards.get(conn, old), EMPTY)
        self.assertIn("板名：未确认", service.export_text(old))
        self.inspect("镜隐迷踪")
        self.start()
        self.inspect("镜隐迷踪")
        self.assertEqual(self.board(), EMPTY)
        self.action(name="奇迹商人", game_id=old)
        self.assertIn("板名：奇迹商人", service.export_text(old))
        self.assertEqual(self.board(), EMPTY)
        self.inspect("镜隐迷踪")
        self.assertIn("板名：镜隐迷踪", service.export_text(self.gid))

    def test_two_consecutive_frames_and_no_repeated_ocr(self):
        self.start()
        before = json.loads(service.state(self.gid))
        for reading in ("镜隐迷踪", None, "镜隐迷踪", "奇迹商人", "镜隐迷踪"):
            self.inspect(reading)
            self.assertEqual(self.board(), EMPTY)
        with patch.object(frames, "capture_frame", side_effect=frames.FrameError("窗口不可见")):
            self.assertIn("窗口不可见", self.inspect(None)["warning"])
        self.inspect("镜隐迷踪")
        self.assertEqual(self.board(), EMPTY)
        self.inspect("镜隐迷踪")
        self.assertIs(self.reader.call_args.args[0], self.phase.call_args.args[0])
        self.inspect("奇迹商人")
        self.assertEqual((self.reader.call_count, self.full.call_count), (7, 8))
        after = json.loads(service.state(self.gid))
        board = after.pop("board")
        before.pop("board")
        self.assertEqual(after, before)
        self.assertEqual((board["name"], board["source"]), ("镜隐迷踪", "auto"))
        self.assertEqual(board["roles"], {"平民": 4, "魔镜少女": 1, "女巫": 1, "猎人": 1,
                                          "守卫": 1, "普通狼人": 3, "觉醒隐狼": 1})
        self.assertIn("模仿后的觉醒隐狼", "".join(board["tips"]))

    def test_unsupported_and_manual_override_idempotency(self):
        self.start()
        self.inspect("unsupported")
        self.assertEqual(self.board(), EMPTY)
        self.inspect("unsupported")
        self.assertEqual(self.board(), dict(EMPTY, source="unsupported"))
        self.assertIn("板名：暂不支持", service.export_text(self.gid))
        self.action(name="奇迹商人", request_id="first")
        self.inspect("镜隐迷踪")
        self.assertEqual(self.reader.call_count, 2)
        board = self.board()
        self.assertEqual((board["name"], board["source"]), ("奇迹商人", "manual"))
        self.assertEqual(board["roles"], {"平民": 4, "预言家": 1, "女巫": 1, "守卫": 1,
                                          "奇迹商人": 1, "普通狼人": 3, "狼王": 1})
        self.assertIn("保留技能", "".join(board["tips"]))
        self.action(name=None)
        self.inspect("镜隐迷踪")
        self.action(name="奇迹商人", request_id="first")
        self.action(name=None, request_id="first", status=409)
        self.assertEqual(self.board(), EMPTY)
        self.inspect("镜隐迷踪")
        self.assertEqual(self.board()["source"], "auto")

    def test_inflight_before_manual_reset_is_discarded(self):
        self.start()
        self.inspect("镜隐迷踪")

        def change(_image):
            self.action(name="奇迹商人")
            self.action(name=None)
            return "镜隐迷踪"

        self.reader.side_effect = change
        self.inspect("镜隐迷踪")
        self.reader.side_effect = None
        self.inspect("镜隐迷踪")
        self.assertEqual(self.board(), EMPTY)
        self.inspect("镜隐迷踪")
        self.assertEqual(self.board()["source"], "auto")

    def test_reject_invalid_input(self):
        self.start()
        self.action(status=400)
        self.action(name="镜隐迷踪", game_id=999, status=404)
        for bad in ("unsupported", "镜隐", [], True):
            self.action(name=bad, status=400)
        self.assertEqual(self.board(), EMPTY)
