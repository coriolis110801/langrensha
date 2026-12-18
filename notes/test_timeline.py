"""模拟两条视觉通道、音频和时钟。只在临时数据库写入。"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import sqlite3
import threading
import unittest
from unittest.mock import patch

from PIL import Image

from notes import ballots, capture, db, frames, phases, service, timeline
from notes.local_ocr import TextBox
from notes.phases import PhaseReading


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        self.enterContext(patch.object(capture, "_session", None))
        self.begin = self.enterContext(patch.object(capture, "begin", side_effect=capture.Session))
        self.enterContext(patch.object(capture, "release_game"))
        self.flush = self.enterContext(patch.object(capture, "wait_flush", return_value=True))
        self.enterContext(patch("notes.number._tesseract", return_value="mock"))
        self.label = self.enterContext(patch("notes.number._read_label", return_value=None))
        self.fast = self.enterContext(patch.object(frames, "capture_number_frame",
                                                  side_effect=lambda: Image.new("RGB", (9, 16))))
        self.full = self.enterContext(patch.object(frames, "capture_frame",
                                                  side_effect=lambda: Image.new("RGB", (9, 16))))
        self.phase = self.enterContext(patch.object(phases, "read_phase"))
        self.votes = self.enterContext(patch.object(ballots, "read_ballots", return_value=()))
        self.clock = self.enterContext(patch.object(db, "now_ms", return_value=1000))
        self.req = self.seq = 0
        self.gid = self.action("new_game", my_seat=4)["game_id"]
        self.token = service.speaker.handle({"op": "number", "game_id": self.gid})["token"]

    def action(self, op, status=200, **values):
        self.req += 1
        if op != "new_game":
            values.setdefault("game_id", self.gid)
        values.setdefault("request_id", str(self.req))
        code, body = service.handle(dict(values, op=op))
        self.assertEqual(code, status, body)
        return json.loads(body)

    def state(self):
        return json.loads(service.state(self.gid))

    def vision(self, op="inspect", **values):
        return service.speaker.handle(dict(values, game_id=self.gid, token=self.token, op=op))

    def tick(self, kind="day", seat=7):
        self.seq += 1
        self.label.return_value = (seat, kind) if kind else None
        return self.vision("tick", seq=self.seq)

    def speech(self, kind="day", seat=7):
        self.tick(kind, seat)
        self.assertEqual(self.tick(kind, seat)["seat"], seat)

    def inspect(self, day, phase, count=2):
        self.phase.return_value = PhaseReading(day, phase)
        for _ in range(count):
            result = self.vision()
        return result

    def check(self, day, number, phase):
        game = self.state()["game"]
        self.assertEqual((game["day"], game["round"], game["phase"]), (day, number, phase))

    def test_speech_timing_without_audio_and_late_day(self):
        self.speech()
        self.clock.return_value += 600
        self.tick()
        self.inspect(4, None, 1)
        self.check(1, 1, "day")
        self.inspect(4, None, 1)
        self.check(4, 1, "day")
        self.tick()
        self.clock.return_value += 600
        self.tick("last_words")
        self.tick("last_words")
        self.clock.return_value += 300
        self.vision("disable")
        state = self.state()
        self.assertEqual([(r["day"], r["phase"], r["seat"], r["duration_ms"])
                          for r in state["timeline"]], [(4, "day", 7, 1200), (4, "last_words", 7, 300)])
        self.assertEqual(state["segments"], [])
        self.begin.assert_not_called()

    def test_separate_rounds_and_repeated_votes(self):
        self.speech("election")
        self.inspect(1, "voting", 1)
        self.check(1, 1, "election")
        self.inspect(1, "voting")
        self.check(1, 1, "sheriff_vote")
        self.speech("election")
        self.check(1, 2, "election")
        self.inspect(1, "sheriff_vote")
        self.speech()
        self.check(1, 1, "day")
        self.inspect(1, "voting")
        self.check(1, 1, "exile_vote")
        self.inspect(1, "waiting")
        self.speech()
        self.check(1, 2, "day")
        self.inspect(1, "exile_vote")
        self.speech("last_words")
        self.check(1, 2, "last_words")
        self.inspect(2, "night")
        self.check(2, 1, "night")
        self.inspect(1, "sheriff_vote")
        self.check(2, 1, "night")
        self.assertIsNone(self.state()["game"]["selected_seat"])

    def test_no_guess_and_failed_ocr_breaks_confirmation(self):
        self.inspect(2, "voting", 1)
        self.phase.side_effect = ValueError("模拟超时")
        self.assertIn("超时", self.vision()["warning"])
        self.phase.side_effect = None
        self.inspect(2, "voting", 1)
        self.check(1, 1, None)
        self.inspect(2, "voting", 1)
        self.check(2, 1, "voting")
        self.inspect(3, "night", 1)
        self.inspect(2, None, 1)
        self.check(2, 1, "voting")

    def test_ballot_history_does_not_move_stage_and_transaction_rolls_back(self):
        self.speech()
        self.inspect(3, None)
        vote = ballots.Ballot("sheriff_vote", 1, 1, ((3, 7),), "overview", False)
        self.votes.return_value = (vote,)

        def check(conn, gid, votes, context):
            self.assertTrue(conn.in_transaction)
            self.assertEqual((gid, votes), (self.gid, (vote,)))
            self.assertEqual(context, dict(day=3, round=1, phase="day", observed_ms=1000,
                                           current_banner=None, current_day=None))

        with patch.object(timeline, "save_ballots", side_effect=check) as save:
            self.inspect(None, None)
            self.assertEqual(save.call_count, 2)
        self.check(3, 1, "day")
        self.inspect(4, "night", 1)
        with patch.object(timeline, "save_ballots", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.vision()
        self.check(3, 1, "day")
        self.assertIsNone(self.state()["timeline"][0]["end_ms"])

    @patch.object(timeline, "save_ballots")
    def test_vote_context_needs_current_confirmed_frame(self, save):
        self.votes.return_value = (ballots.Ballot("exile_vote", None, 1, ((3, 7),), "announcement", False),)
        self.speech()
        self.inspect(1, "voting")
        contexts = [call.args[-1] for call in save.call_args_list]
        self.assertEqual([(ctx["current_day"], ctx["current_banner"], ctx["phase"]) for ctx in contexts],
                         [(None, None, "day"), (1, "voting", "exile_vote")])
        self.inspect(None, None, 1)
        self.assertIsNone(save.call_args.args[-1]["current_banner"])
        self.assertIsNone(save.call_args.args[-1]["current_day"])

    def test_manual_priority_idempotency_and_validation(self):
        self.speech()
        for bad in (dict(day=True), dict(round=0), dict(phase=[]), dict(phase="vote")):
            self.action("set_context", 400, **dict(dict(day=3, round=2, phase="day"), **bad))
        values = dict(day=3, round=2, phase="election", request_id="context")
        self.action("set_context", **values)
        self.check(3, 2, "election")
        self.assertIsNotNone(self.state()["timeline"][0]["end_ms"])
        with self.assertRaises(db.ApiError):
            self.vision()
        self.token = self.vision("reuse")["token"]
        self.seq = 0
        self.action("set_context", **values)
        self.speech("election")
        self.action("set_context", 409, **dict(values, round=1))
        self.action("set_context", day=1, round=1, phase=None)
        self.check(1, 1, None)

    def test_live_segment_flush_same_seat_and_failed_change(self):
        self.speech()
        self.action("start", consent=True)
        self.inspect(4, None)
        self.assertEqual(self.flush.call_count, 1)
        self.flush.return_value = False
        with self.assertRaises(db.ApiError):
            self.tick("last_words")
        self.assertFalse(capture.current().hold)
        self.check(4, 1, "day")
        self.flush.return_value = True
        self.speech("last_words")
        self.action("set_context", day=4, round=2, phase="day")
        rows = self.state()["segments"]
        self.assertTrue(all(row["day"] == 4 for row in rows))
        self.assertEqual([(row["round"], row["seat"], row["phase"]) for row in rows
                          if row["channel"] == "game"],
                         [(1, 7, "day"), (1, 7, "day"), (1, 7, "last_words"), (2, 7, "day")])
        self.assertEqual([(row["seat"], row["phase"]) for row in rows
                          if row["channel"] == "mic"], [(4, "day")])

    def test_inspect_single_flight_does_not_hold_tick_or_apply_old_frame(self):
        self.inspect(3, "night", 1)
        started, release = threading.Event(), threading.Event()

        def slow(image):
            started.set()
            self.assertTrue(release.wait(3))
            return PhaseReading(3, "night")

        self.phase.side_effect = slow
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.vision)
            try:
                self.assertTrue(started.wait(2))
                with self.assertRaises(db.ApiError) as conflict:
                    self.vision()
                self.assertEqual(conflict.exception.status, 409)
                self.speech()
            finally:
                release.set()
            self.assertTrue(future.result(timeout=2)["warning"])
        self.check(1, 1, "day")

    def test_disabled_stale_slow_result_and_preview_rejected(self):
        self.speech()
        self.phase.side_effect = lambda image: (self.vision("disable"), PhaseReading(2, "night"))[1]
        with self.assertRaises(db.ApiError):
            self.vision()
        self.check(1, 1, "day")
        self.token = service.speaker.handle(dict(op="preview", game_id=self.gid))["token"]
        with self.assertRaises(db.ApiError):
            self.vision()

    def test_disconnect_restart_and_new_game(self):
        self.speech()
        self.clock.return_value += 1000
        self.tick()
        self.clock.return_value += 6000
        self.assertEqual(self.state()["timeline"][0]["end_ms"], 2000)
        self.speech()
        self.clock.return_value += 200
        with db.lock:
            db.recover(db.connect())
        self.assertEqual(self.state()["timeline"][1]["end_ms"], 8000)
        self.speech()
        gid = self.action("new_game", my_seat=6)["game_id"]
        self.assertEqual(self.state()["timeline"][-1]["end_ms"], 8200)
        self.assertEqual(json.loads(service.state(gid))["timeline"], [])
        with self.assertRaises(db.ApiError):
            self.vision()

    def test_unexpected_quit_and_auto_pause_use_last_observation(self):
        self.speech()
        self.clock.return_value += 500
        self.tick()
        self.clock.return_value += 200
        self.fast.side_effect = frames.FrameError("读取失败")
        self.tick()
        self.assertEqual(self.state()["timeline"][0]["end_ms"], 1500)
        self.fast.side_effect = lambda: Image.new("RGB", (9, 16))
        self.speech()
        self.action("start", consent=True)
        self.clock.return_value += 1000
        capture._complete(capture.current(), "")
        self.assertEqual(self.state()["timeline"][1]["end_ms"], 1700)
        with self.assertRaises(db.ApiError):
            self.vision()


class CompatibilityTests(unittest.TestCase):
    def test_migrate_existing_tables_twice(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript("""
            CREATE TABLE games (id INTEGER PRIMARY KEY, day INTEGER);
            CREATE TABLE segments (id INTEGER PRIMARY KEY, text TEXT);
            INSERT INTO games VALUES (7,3);
            INSERT INTO segments VALUES (11,'旧记录');
        """)
        db._schema(conn)
        db._schema(conn)
        self.assertEqual(conn.execute("SELECT day,phase,day_known FROM games").fetchone(), (3,None,1))
        self.assertEqual(conn.execute("SELECT text,phase FROM segments").fetchone(), ("旧记录",None))

    @patch("notes.phases.recognize_text")
    def test_night_heading_has_priority(self, ocr):
        ocr.return_value = (TextBox("第", 30, 110, 78, 160, 1),
                            TextBox("4", 100, 55, 171, 164, 1),
                            TextBox("晚", 198, 110, 248, 160, 1))
        self.assertEqual(phases.read_phase(Image.new("RGB", (1440, 2560))), PhaseReading(4, "night"))
        self.assertEqual(ocr.call_count, 1)
