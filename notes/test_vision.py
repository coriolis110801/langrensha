"""只用合成画面、临时库和模拟音频会话。"""

import base64
import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")

import django

django.setup()

from django.test import Client

from notes import capture, db, frames, service
from notes.test_speaker import _frame, _POINTS, _SIZE

_URL = "/notes/vision/"
_CALIBRATION = {"points": _POINTS[:2], "active": 1, "size": _SIZE}


class VisionTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, NOTES_DB=str(Path(tmp) / "notes.sqlite3")))
        db.reset()
        self.addCleanup(db.reset)
        self.enterContext(patch.object(capture, "_session", None))
        self.begin = self.enterContext(patch.object(capture, "begin", side_effect=capture.Session))
        self.enterContext(patch.object(capture, "release_game"))
        self.flush = self.enterContext(patch.object(capture, "wait_flush", return_value=True))
        self.read = self.enterContext(patch.object(frames, "capture_frame", side_effect=lambda: _frame(1)))
        self.number_frame = self.enterContext(patch.object(frames, "capture_number_frame", side_effect=AssertionError))
        self.addCleanup(service.speaker._clear)
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        self.client.get("/notes/")
        self.headers = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}
        self.rid = 0
        self.gid = self.action("new_game", my_seat=7)["game_id"]

    def action(self, op, status=200, **kw):
        self.rid += 1
        if op != "new_game":
            kw.setdefault("game_id", self.gid)
        kw.setdefault("request_id", str(self.rid))
        actual, body = service.handle(dict(kw, op=op))
        self.assertEqual(actual, status, body)
        return json.loads(body)

    def post(self, op, status=200, **kw):
        kw.setdefault("game_id", self.gid)
        resp = self.client.post(_URL, dict(kw, op=op), content_type="application/json", **self.headers)
        self.assertEqual(resp.status_code, status, resp.content[:150])
        self.assertIn("no-store", resp["Cache-Control"])
        self.assertEqual(resp.json()["ok"], status == 200)
        return resp.json()

    def game(self):
        with db.lock:
            return db.get_game(db.connect(), self.gid)

    def calibrate(self):
        self.read.side_effect = lambda: _frame(1)
        token = self.post("preview")["token"]
        return self.post("calibrate", token=token, **_CALIBRATION)["token"]

    def tick(self, token, seq, status=200):
        return self.post("tick", status, token=token, seq=seq)

    def test_permissions_and_arguments(self):
        self.assertEqual(self.client.get(_URL).status_code, 405)
        self.assertEqual(self.client.post(_URL).status_code, 403)
        remote = self.client.post(_URL, REMOTE_ADDR="192.0.2.1", **self.headers)
        self.assertEqual(remote.status_code, 403)
        self.assertIn("no-store", remote["Cache-Control"])
        for raw in ("[", "null", "[]", "{}"):
            resp = self.client.post(_URL, raw, content_type="application/json", **self.headers)
            self.assertEqual(resp.status_code, 400)
        for gid in (True, "1", 0, 1.0):
            self.post("preview", 400, game_id=gid)
        self.post("start", 400)
        self.post("tick", 400, seq=1)
        self.post("preview", 409, game_id=5678)
        self.read.assert_not_called()
        self.begin.assert_not_called()

    @patch("notes.number.shutil.which", return_value=None)
    def test_number_missing_dependency(self, which):
        self.post("number", 400, game_id=True)
        self.post("number", 409, game_id=self.gid + 1)
        which.assert_not_called()
        self.assertIn("未找到 Tesseract", self.post("number", 503)["error"])
        self.read.assert_not_called()
        self.number_frame.assert_not_called()
        self.begin.assert_not_called()

    @patch("notes.number.shutil.which", return_value="tesseract")
    @patch("notes.number._read_label", return_value=(12, "day"))
    def test_number_selection_failure_and_manual_override(self, recognize, which):
        opened = self.post("number")
        self.assertEqual(set(opened), {"ok", "token"})
        token = opened["token"]
        self.addCleanup(self.read.assert_not_called)
        self.number_frame.assert_not_called()
        self.number_frame.side_effect = lambda: _frame(1)
        for seq, expected in [(1, None), (2, 12)]:
            tick = self.tick(token, seq)
            self.assertIsNone(tick["score"])
            self.assertEqual(tick["seat"], expected)
            self.assertEqual(self.game()["selected_seat"], expected)
        self.assertEqual(self.number_frame.call_count, 2)
        self.assertEqual(recognize.call_count, 2)
        self.begin.assert_not_called()
        self.action("start", status=400)
        self.action("start", consent=True)
        recognize.side_effect = ValueError("号码识别超时，请重试")
        failed = self.tick(token, 3)
        self.assertIn("号码识别超时", failed["warning"])
        self.assertIsNone(self.game()["selected_seat"])
        self.assertFalse(capture._allow(capture.current(), "game"))
        recognize.side_effect = None
        self.assertIsNone(self.tick(token, 4)["seat"])

        def manual_during_read(image, *, recognize):
            self.action("select", seat=5)
            return 12, "day"

        recognize.side_effect = manual_during_read
        self.tick(token, 5, 409)
        self.assertEqual(self.game()["selected_seat"], 5)
        self.tick(token, 6, 409)
        recognize.side_effect = None
        new = self.post("reuse", token=token)["token"]
        self.tick(token, 1, 409)
        self.assertIsNone(self.tick(new, 1)["seat"])
        self.assertEqual(self.tick(new, 2)["seat"], 12)
        self.action("pause")
        self.tick(new, 3, 409)
        self.post("disable", token=new)
        self.post("reuse", 409, token=new)
        self.begin.assert_called_once()

    @patch("notes.number.shutil.which", return_value="tesseract")
    @patch("notes.number._read_label", return_value=(7, "day"))
    def test_number_capture_failure_and_disable_during_capture(self, recognize, which):
        self.addCleanup(self.read.assert_not_called)
        token = self.post("number")["token"]
        self.number_frame.side_effect = [_frame(1), _frame(1), frames.FrameError("读取超时"), _frame(1)]
        self.assertIsNone(self.tick(token, 1)["seat"])
        self.assertEqual(self.tick(token, 2)["seat"], 7)
        self.assertEqual(self.tick(token, 3)["warning"], "读取超时")
        self.assertIsNone(self.game()["selected_seat"])
        self.assertIsNone(self.tick(token, 4)["seat"])

        def disable_during_read():
            self.post("disable", token=token)
            return _frame(1)

        self.number_frame.side_effect = disable_during_read
        self.tick(token, 5, 409)
        self.tick(token, 6, 409)
        self.assertIsNone(self.game()["selected_seat"])
        self.assertEqual(self.number_frame.call_count, 5)
        self.assertEqual(recognize.call_count, 4)
        self.begin.assert_not_called()

    def test_single_preview_expiry_retry_and_disposal(self):
        self.read.side_effect = frames.FrameError("请检查前台")
        self.assertEqual(self.post("preview", 503)["error"], "请检查前台")
        self.read.side_effect = lambda: _frame(1)
        preview = self.post("preview")
        self.assertTrue(preview["image"].startswith("data:image/png;base64,"))
        self.assertTrue(base64.b64decode(preview["image"].split(",")[1]).startswith(b"\x89PNG"))
        old = service.speaker._current
        newer = self.post("preview")["token"]
        self.assertNotEqual(newer, preview["token"])
        self.assertTrue(old.timer.finished.is_set())
        with self.assertRaises(ValueError):
            old.image.load()
        service.speaker._expire(old.token)
        self.post("calibrate", 409, token=old.token, **_CALIBRATION)
        self.post("calibrate", 400, token=newer, **dict(_CALIBRATION, active=True))
        image = service.speaker._current.image
        token = self.post("calibrate", token=newer, **_CALIBRATION)["token"]
        with self.assertRaises(ValueError):
            image.load()
        self.assertNotEqual(newer, token)
        self.tick(newer, 1, 409)
        self.post("reuse", 409, token=token)
        self.assertEqual(self.read.call_count, 3)
        expiring = self.post("preview")["token"]
        state = service.speaker._current
        self.assertEqual(state.timer.interval, 300)
        with patch("notes.vision.time.monotonic", return_value=state.expires):
            self.post("calibrate", 409, token=expiring, **_CALIBRATION)
        self.assertIsNone(service.speaker._current)
        with patch("notes.vision._PREVIEW_SECONDS", 0.01):
            self.post("preview")
            current = service.speaker._current
            if current:
                current.timer.join(2)
            self.assertIsNone(service.speaker._current)

    def test_idle_sequence_failure_and_no_writes_for_same_seat(self):
        token = self.calibrate()
        for seq, status in [(True, 400), (1.0, 400), (0, 409), (2, 409)]:
            self.tick(token, seq, status)
        self.tick("bogus", 1, 409)
        self.assertEqual(self.read.call_count, 1)
        conn = db.connect()
        writes = conn.total_changes
        self.assertIsNone(self.tick(token, 1)["seat"])
        self.assertEqual(conn.total_changes, writes)
        self.tick(token, 1, 409)
        self.assertEqual(self.tick(token, 2)["seat"], 1)
        writes = conn.total_changes
        self.assertEqual(self.tick(token, 3)["seat"], 1)
        self.assertEqual(conn.total_changes, writes)
        self.read.side_effect = frames.FrameError("读取超时")
        self.assertEqual(self.tick(token, 4),
                         {"ok": True, "seq": 4, "seat": None, "score": None, "warning": "读取超时"})
        self.assertIsNone(self.game()["selected_seat"])
        self.read.side_effect = lambda: _frame(1)
        self.assertIsNone(self.tick(token, 5)["seat"])
        self.assertEqual(self.tick(token, 6)["seat"], 1)
        self.assertEqual(self.read.call_count, 7)
        self.number_frame.assert_not_called()
        self.assertFalse(self.game()["consent"])
        self.assertEqual(self.game()["status"], "idle")
        self.post("disable", token=token)
        self.tick(token, 7, 409)
        self.post("reuse", 409, token=token)
        self.assertEqual(self.game()["selected_seat"], 1)
        self.begin.assert_not_called()

    def test_live_flush_empty_mic_only_resume_and_consent(self):
        self.action("select", seat=2)
        self.action("start", status=400)
        self.begin.assert_not_called()
        self.action("start", consent=True)
        session = capture.current()
        token = self.calibrate()
        self.action("select", status=400, seat=None)
        def flush(session, timeout):
            self.assertTrue(session.hold)
            capture.publish(session, [{"source": c, "text": c, "final": True}
                                      for c in ("mic", "game") if capture._allow(session, c)])
            return True

        self.flush.side_effect = flush
        self.assertIsNone(self.tick(token, 1)["seat"])
        self.assertFalse(session.hold)
        self.assertFalse(capture._allow(session, "game"))
        self.assertTrue(capture._allow(session, "mic"))
        self.assertEqual(self.tick(token, 2)["seat"], 1)
        self.assertEqual(self.tick(token, 3)["seat"], 1)
        self.assertEqual(self.flush.call_count, 2)
        self.assertTrue(capture._allow(session, "game"))
        self.assertFalse(capture._allow(session, "mic"))
        rows = db.list_segments(db.connect(), self.gid)
        self.assertEqual([(r["seq"], r["channel"], r["seat"], r["text"]) for r in rows], [
            (1, "game", 2, "game"), (2, "mic", 7, "mic"),
            (3, "game", 1, ""), (3, "mic", 7, "")])
        self.read.side_effect = frames.FrameError("读取超时")
        self.assertIsNone(self.tick(token, 4)["seat"])
        self.assertFalse(capture._allow(session, "game"))
        self.assertTrue(capture._allow(session, "mic"))
        self.action("pause")
        self.tick(token, 5, 409)
        token = self.post("reuse", token=token)["token"]
        self.read.side_effect = lambda: _frame(1)
        self.assertIsNone(self.tick(token, 1)["seat"])
        self.assertEqual(self.tick(token, 2)["seat"], 1)
        self.assertEqual(self.game()["status"], "paused")
        self.action("resume", status=400, consent=False)
        self.begin.assert_called_once()

    def test_manual_priority_reuse_and_idempotency(self):
        token = self.calibrate()
        for op, kwargs in [("select", {"seat": None}), ("next_day", {}), ("next_round", {})]:
            self.assertIsNone(self.tick(token, 1)["seat"])
            self.action(op, request_id=op, **kwargs)
            self.tick(token, 2, 409)
            new = self.post("reuse", token=token)["token"]
            self.tick(token, 1, 409)
            self.action(op, request_id=op, **kwargs)
            token = new
        self.assertIsNone(self.tick(token, 1)["seat"])
        self.assertEqual(self.game()["day"], 2)
        self.assertEqual(self.game()["round"], 2)
        latest = self.action("new_game", my_seat=6)["game_id"]
        self.post("preview", 409)
        self.post("reuse", 409, token=token, game_id=latest)
        self.gid = latest
        token = self.calibrate()
        self.action("stop")
        self.assertIsNone(service.speaker._current)
        self.tick(token, 1, 409)
        self.post("preview", 409)

    def test_concurrent_tick_and_manual_or_disable_while_reading(self):
        for manual in (True, False):
            token = self.calibrate()
            self.tick(token, 1)
            ready, release = threading.Event(), threading.Event()

            def delayed():
                ready.set()
                self.assertTrue(release.wait(3))
                return _frame(1)

            self.read.side_effect = delayed
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(self.tick, token, 2, 409)
                try:
                    self.assertTrue(ready.wait(2))
                    self.tick(token, 3, 409)
                    self.post("preview", 409)
                    if manual:
                        self.action("select", seat=2)
                    else:
                        self.post("disable", token=token)
                finally:
                    release.set()
                pending.result(timeout=3)
            self.assertEqual(self.game()["selected_seat"], 2 if manual else None)

    def test_audio_start_during_preselection_skips_frame_then_continues(self):
        token = self.calibrate()
        self.tick(token, 1)
        self.assertEqual(self.tick(token, 2)["seat"], 1)

        def begin():
            self.action("start_demo", consent=True)
            return _frame(2)

        self.read.side_effect = begin
        skipped = self.tick(token, 3)
        self.assertEqual(skipped["seat"], 1)
        self.assertIsNone(skipped["score"])
        self.assertTrue(skipped["warning"])
        self.read.side_effect = lambda: _frame(2)
        self.assertIsNone(self.tick(token, 4)["seat"])
        self.assertEqual(self.tick(token, 5)["seat"], 2)
        self.assertEqual(self.game()["mode"], "demo")
        self.begin.assert_called_once()

    def test_auto_pause_during_flush_and_timeout_reject_old_candidate(self):
        self.action("start_demo", consent=True)
        token = self.calibrate()
        session = capture.current()
        self.flush.return_value = False
        self.tick(token, 1, 400)
        self.assertFalse(session.hold)
        self.assertEqual(self.game()["selected_seat"], 1)

        def finish(session, timeout):
            capture._complete(session, "")
            return True

        self.flush.side_effect = finish
        self.tick(token, 2, 409)
        self.assertFalse(session.hold)
        self.assertEqual(self.game()["status"], "paused")
        self.assertEqual(self.game()["selected_seat"], 1)
        self.tick(token, 3, 409)
        new = self.post("reuse", token=token)["token"]
        self.assertIsNone(self.tick(new, 1)["seat"])
