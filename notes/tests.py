"""临时库测试。不启动真实 Capture，不写 db.sqlite3。"""

import json
import os
import shutil
import socket
import stat
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

_BOOT = tempfile.mkdtemp(prefix="notes-boot-")
os.environ["NOTES_DB"] = str(Path(_BOOT) / "boot.sqlite3")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")

import django

django.setup()

from django.middleware.csrf import _get_new_csrf_string
from django.test import Client


class LocalClient(Client):
    def request(self, **request):
        request.setdefault("HTTP_HOST", "127.0.0.1")
        return super().request(**request)

from asr.engine import MODEL_NAME
from notes import capture, db

ROOT = Path(__file__).resolve().parents[1]
_ORIG_MODEL_DIR = os.environ.get("NOTES_MODEL_DIR")
MODEL = Path(_ORIG_MODEL_DIR) if _ORIG_MODEL_DIR else ROOT / ".models" / MODEL_NAME

EXIT_SCRIPT = """#!/bin/sh
echo diagnostic-token >&2
if [ -n "$NOTES_TEST_COUNT" ]; then
  printf x >> "$NOTES_TEST_COUNT"
fi
exit 2
"""

LIVE_SCRIPT = """#!/usr/bin/env python3
import base64
import json
import os
import select
import sys
pcm = base64.b64encode(b"\\x00" * 640).decode("ascii")
sys.stderr.write("diagnostic-token\\n")
sys.stderr.flush()
marker = os.environ.get("NOTES_TEST_MARKER", "")
mic = 0
game = 0
while True:
    readable, _, _ = select.select([sys.stdin], [], [], 0.05)
    if readable:
        chunk = os.read(sys.stdin.fileno(), 1)
        if chunk == b"":
            if marker:
                with open(marker, "w", encoding="utf-8") as handle:
                    handle.write("eof")
            break
    print(json.dumps({"source": "mic", "ts_ms": mic * 20, "pcm": pcm}), flush=True)
    mic += 1
    print(json.dumps({"source": "game", "ts_ms": game * 20, "pcm": pcm}), flush=True)
    game += 1
"""


def _local_database_stats():
    """允许已有数据库，仅检查测试期间文件是否变化。"""
    stats = {}
    for path in (ROOT / "db.sqlite3", ROOT / ".notes" / "history.sqlite3"):
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        stats[path] = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return stats


class NotesTest(unittest.TestCase):
    def setUp(self):
        self.local_before = _local_database_stats()
        capture.shutdown_for_tests()
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "n.sqlite3"
        os.environ["NOTES_DB"] = str(self.db_path)
        os.environ.pop("NOTES_MODEL_DIR", None)
        os.environ.pop("NOTES_TEST_MARKER", None)
        os.environ.pop("NOTES_TEST_COUNT", None)
        db.reset()
        self._bin = capture.CAPTURE_BIN
        capture.CAPTURE_BIN = Path(self.tmp.name) / "missing-capture"
        self.client = LocalClient(enforce_csrf_checks=True)
        self._seq = 0

    def tearDown(self):
        capture.shutdown_for_tests()
        capture.CAPTURE_BIN = self._bin
        if _ORIG_MODEL_DIR is None:
            os.environ.pop("NOTES_MODEL_DIR", None)
        else:
            os.environ["NOTES_MODEL_DIR"] = _ORIG_MODEL_DIR
        db.reset()
        self.tmp.cleanup()
        self.assertEqual(_local_database_stats(), self.local_before)

    def rid(self):
        self._seq += 1
        return f"r{self._seq}"

    def act(self, op, **fields):
        fields["op"] = op
        fields.setdefault("request_id", self.rid())
        secret = _get_new_csrf_string()
        self.client.cookies["csrftoken"] = secret
        response = self.client.post(
            "/notes/action/",
            fields,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=secret,
        )
        body = None
        ctype = response.headers.get("Content-Type", "")
        if ctype.startswith("application/json"):
            body = response.json()
        return response, body

    def state(self, game_id=None):
        url = "/notes/state/" if game_id is None else f"/notes/state/?game_id={game_id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def peek(self, game_id):
        with db.lock:
            return db.get_game(db.connect(), game_id)

    def script(self, name, source):
        path = Path(self.tmp.name) / name
        path.write_text(source, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        return path

    def test_routes_localhost_csrf_and_empty_state(self):
        self.assertEqual(self.client.get("/notes/state/", REMOTE_ADDR="8.8.8.8").status_code, 403)
        missing = self.client.post(
            "/notes/action/",
            {"request_id": "x", "op": "new_game", "my_seat": 1},
            content_type="application/json",
        )
        self.assertEqual(missing.status_code, 403)
        secret = _get_new_csrf_string()
        self.client.cookies["csrftoken"] = secret
        remote = self.client.post(
            "/notes/action/",
            {"request_id": "x", "op": "new_game", "my_seat": 1},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=secret,
            REMOTE_ADDR="8.8.8.8",
        )
        self.assertEqual(remote.status_code, 403)
        self.assertEqual(remote.json()["error"], "仅限本机")
        page = self.client.get("/notes/")
        self.assertEqual(page.status_code, 200)
        page_v6 = self.client.get("/notes/", REMOTE_ADDR="::1")
        self.assertEqual(page_v6.status_code, 200)
        empty = self.state()
        self.assertEqual(
            empty,
            {
                "ok": True,
                "demo": False,
                "error": "",
                "game": None,
                "board": {"name": None, "source": "unknown", "roles": {}, "tips": []},
                "claims": [],
                "warnings": [],
                "interim": {"mic": "", "game": ""},
                "segments": [],
                "timeline": [],
                "votes": [],
                "pending_ballots": [],
                "players": [],
                "games": [],
            },
        )

    def test_new_game_validation_idempotency_and_history(self):
        bad, body = self.act("new_game", my_seat=True)
        self.assertEqual(bad.status_code, 400, body)
        self.assertEqual(self.state()["games"], [])
        for value in (0, 13, "7", 1.5):
            response, body = self.act("new_game", my_seat=value)
            self.assertEqual(response.status_code, 400, body)
        response, body = self.act("new_game", request_id="a" * 64, my_seat=7)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(body["request_id"], "a" * 64)
        gid = body["game_id"]
        replay, again = self.act("new_game", request_id="a" * 64, my_seat=7)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(again, body)
        self.assertEqual(len(self.state()["games"]), 1)
        conflict, body = self.act("new_game", request_id="a" * 64, my_seat=8)
        self.assertEqual(conflict.status_code, 409, body)
        self.assertEqual(body["error"], "幂等冲突")
        self.assertEqual(len(self.state()["games"]), 1)
        long_id, body = self.act("new_game", request_id="b" * 65, my_seat=7)
        self.assertEqual(long_id.status_code, 400, body)
        second, body = self.act("new_game", my_seat=3)
        self.assertEqual(second.status_code, 200, body)
        latest = self.state()
        self.assertEqual(latest["game"]["id"], body["game_id"])
        self.assertIsNone(latest["game"]["mode"])
        self.assertFalse(latest["game"]["consent"])
        self.assertEqual(latest["game"]["status"], "idle")
        self.assertEqual(latest["game"]["day"], 1)
        self.assertEqual(latest["game"]["round"], 1)
        self.assertIsNone(latest["game"]["selected_seat"])
        older = self.state(gid)
        self.assertEqual(older["game"]["id"], gid)
        self.assertEqual(older["game"]["my_seat"], 7)
        missing, _body = self.act("select", game_id=999, seat=1)
        self.assertEqual(missing.status_code, 404)
        export = self.client.get("/notes/export/")
        self.assertEqual(export.status_code, 400)
        exported = self.client.get(f"/notes/export/?game_id={gid}")
        self.assertEqual(exported.status_code, 200)
        self.assertIn(f'filename="notes-{gid}.md"', exported["Content-Disposition"])
        self.assertNotIn("演示", exported.content.decode().splitlines()[0])
        unknown = self.client.get("/notes/state/?game_id=404")
        self.assertEqual(unknown.status_code, 404)

    def test_turn_rules_edit_recover_and_schema(self):
        _response, body = self.act("new_game", my_seat=4)
        gid = body["game_id"]
        response, body = self.act("select", game_id=gid, seat=2)
        self.assertEqual(response.status_code, 200, body)
        response, body = self.act("next_round", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        game = self.state(gid)["game"]
        self.assertEqual(game["status"], "idle")
        self.assertEqual(game["round"], 2)
        self.assertIsNone(game["selected_seat"])
        response, body = self.act("next_day", game_id=gid)
        self.assertEqual(self.peek(gid)["day"], 2)
        self.assertEqual(self.peek(gid)["round"], 1)
        response, _body = self.act("pause", game_id=gid)
        self.assertEqual(response.status_code, 400)
        response, body = self.act("start", game_id=gid, consent=False)
        self.assertEqual(response.status_code, 400, body)
        self.assertEqual(self.peek(gid)["status"], "idle")
        self.assertEqual(self.peek(gid)["error"], "")
        response, body = self.act("start", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("座位", body["error"])
        self.assertEqual(self.peek(gid)["status"], "idle")
        response, body = self.act("select", game_id=gid, seat=9)
        self.assertEqual(response.status_code, 200, body)
        response, body = self.act("start", game_id=gid)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("同意", body["error"])
        self.assertNotIn("Capture.app", str(capture.CAPTURE_BIN))
        response, body = self.act("start", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400, body)
        self.assertEqual(body["error"], "采集程序不存在")
        self.assertEqual(self.peek(gid)["status"], "idle")
        self.assertEqual(self.state(gid)["error"], "采集程序不存在")
        response, body = self.act("stop", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        response, _body = self.act("select", game_id=gid, seat=1)
        self.assertEqual(response.status_code, 400)
        response, _body = self.act("next_round", game_id=gid)
        self.assertEqual(response.status_code, 400)

        with db.lock:
            conn = db.connect()
            with db.transaction(conn):
                conn.execute(
                    """
                    INSERT INTO segments (
                        game_id, day, "round", seq, channel, seat, start_ms, end_ms,
                        duration_ms, text, note
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (gid, 1, 1, 1, "mic", 4, 10, 20, 10, "麦稿", ""),
                )
                conn.execute(
                    """
                    INSERT INTO segments (
                        game_id, day, "round", seq, channel, seat, start_ms, end_ms,
                        duration_ms, text, note
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (gid, 1, 1, 1, "game", 2, 10, 20, 10, "游戏稿", ""),
                )
                open_mic = conn.execute(
                    """
                    INSERT INTO segments (
                        game_id, day, "round", seq, channel, seat, start_ms, text, note
                    ) VALUES (?,?,?,?,?,?,?,?,?)
                    """,
                    (gid, 1, 1, 2, "mic", 4, 30, "", ""),
                ).lastrowid
        segments = self.state(gid)["segments"]
        self.assertEqual([item["channel"] for item in segments[:2]], ["game", "mic"])
        game_id = segments[0]["id"]
        response, body = self.act(
            "edit", game_id=gid, segment_id=game_id, seat=8, text="改写", note="手记"
        )
        self.assertEqual(response.status_code, 200, body)
        response, body = self.act("edit", game_id=gid, segment_id=segments[1]["id"], seat=5)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("麦克风", body["error"])
        response, body = self.act("edit", game_id=gid, segment_id=open_mic, text="不行")
        self.assertEqual(response.status_code, 400, body)
        edited = self.state(gid)["segments"][0]
        self.assertEqual(edited["seat"], 8)
        self.assertEqual(edited["text"], "改写")
        self.assertEqual(edited["note"], "手记")

        with db.lock:
            conn = db.connect()
            db.close_open(conn, gid, 80)
            left = db.get_segment(conn, open_mic)
            self.assertIsNone(left)
            conn.execute("UPDATE games SET status='live', mode='live' WHERE id=?", (gid,))
            conn.execute(
                """
                INSERT INTO segments (
                    game_id, day, "round", seq, channel, seat, start_ms, text, note
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (gid, 2, 1, 1, "mic", 4, 1000, "", ""),
            )
            conn.execute(
                """
                INSERT INTO segments (
                    game_id, day, "round", seq, channel, seat, start_ms, text, note
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (gid, 2, 1, 1, "game", 8, 1000, "", ""),
            )
            conn.execute(
                """
                INSERT INTO segments (
                    game_id, day, "round", seq, channel, seat, start_ms, text, note
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (gid, 2, 1, 2, "mic", 4, 1000, "已存", ""),
            )
            db.recover(conn)
            game = db.get_game(conn, gid)
            rows = db.list_segments(conn, gid)
        self.assertEqual(game["status"], "paused")
        self.assertEqual(game["error"], db.CRASH_ERROR)
        day2 = [row for row in rows if row["day"] == 2]
        self.assertFalse(any(row["channel"] == "mic" and row["text"] == "" for row in day2))
        kept = [row for row in day2 if row["text"] == "已存"]
        self.assertEqual(len(kept), 1)
        self.assertIsNotNone(kept[0]["end_ms"])
        self.assertGreater(kept[0]["duration_ms"], 0)
        blank_game = [row for row in day2 if row["channel"] == "game"]
        self.assertEqual(len(blank_game), 1)
        self.assertIsNotNone(blank_game[0]["end_ms"])

        raw = sqlite3.connect(self.db_path)
        for table in ("games", "segments", "actions"):
            info = raw.execute(f"PRAGMA table_info({table})").fetchall()
            names = " ".join(item[1] for item in info).lower()
            self.assertNotIn("audio", names)
            self.assertNotIn("pcm", names)
            self.assertNotIn("wav", names)
            self.assertFalse(any(item[2].lower() == "blob" for item in info))
        raw.close()
        old = os.environ.pop("NOTES_DB")
        try:
            self.assertEqual(db.db_path(), ROOT / ".notes" / "history.sqlite3")
        finally:
            os.environ["NOTES_DB"] = old
        self.assertIsNone(os.environ.get("NOTES_MODEL_DIR"))
        self.assertEqual(capture.model_dir(), ROOT / ".models" / MODEL_NAME)
        os.environ["NOTES_MODEL_DIR"] = str(MODEL)
        try:
            self.assertEqual(capture.model_dir(), MODEL)
        finally:
            os.environ.pop("NOTES_MODEL_DIR")

    def test_failed_capture_hides_stderr_and_replays(self):
        count = Path(self.tmp.name) / "count"
        os.environ["NOTES_TEST_COUNT"] = str(count)
        capture.CAPTURE_BIN = self.script("exit2", EXIT_SCRIPT)
        self.assertNotIn("Capture.app", str(capture.CAPTURE_BIN))
        _response, body = self.act("new_game", my_seat=6)
        gid = body["game_id"]
        self.act("select", game_id=gid, seat=2)
        response, body = self.act("start", game_id=gid, consent=True, request_id="once")
        self.assertEqual(response.status_code, 400, body)
        self.assertEqual(body["error"], "麦克风或系统音频权限被拒绝")
        self.assertNotIn("diagnostic", body["error"])
        self.assertEqual(self.peek(gid)["status"], "idle")
        self.assertEqual(count.read_text(encoding="utf-8"), "x")
        replay, again = self.act("start", game_id=gid, consent=True, request_id="once")
        self.assertEqual(replay.status_code, 400)
        self.assertEqual(again, body)
        self.assertEqual(count.read_text(encoding="utf-8"), "x")
        self.assertEqual(self.peek(gid)["status"], "idle")

    def test_live_fake_capture_seat_pause_heartbeat_and_resume(self):
        if not MODEL.is_dir():
            self.skipTest("model missing")
        os.environ["NOTES_MODEL_DIR"] = str(MODEL)
        marker = Path(self.tmp.name) / "eof"
        os.environ["NOTES_TEST_MARKER"] = str(marker)
        capture.CAPTURE_BIN = self.script("live", LIVE_SCRIPT)
        self.assertNotIn("Capture.app", str(capture.CAPTURE_BIN))
        _response, body = self.act("new_game", my_seat=4)
        gid = body["game_id"]
        self.act("select", game_id=gid, seat=2)
        response, body = self.act("start", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 200, body)
        viewed = self.state(gid)
        self.assertEqual(viewed["error"], "")
        self.assertNotIn("diagnostic", viewed["error"])
        self.assertEqual(viewed["game"]["status"], "live")
        self.assertEqual(viewed["game"]["mode"], "live")
        self.assertEqual(
            [(item["channel"], item["seat"], item["end_ms"]) for item in viewed["segments"]],
            [("game", 2, None), ("mic", 4, None)],
        )
        self.assertEqual(viewed["segments"][0]["seq"], viewed["segments"][1]["seq"])
        response, body = self.act("select", game_id=gid, seat=5)
        self.assertEqual(response.status_code, 200, body)
        moved = self.state(gid)
        closed = [item for item in moved["segments"] if item["end_ms"] is not None]
        opened = [item for item in moved["segments"] if item["end_ms"] is None]
        self.assertFalse(any(item["channel"] == "mic" and item["text"] == "" for item in closed))
        self.assertTrue(any(item["channel"] == "game" and item["seat"] == 2 for item in closed))
        self.assertEqual(
            [(item["channel"], item["seat"]) for item in opened],
            [("game", 5), ("mic", 4)],
        )
        response, body = self.act("select", game_id=gid, seat=None)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("暂停", body["error"])
        self.assertEqual(self.peek(gid)["status"], "live")
        self.assertEqual(self.peek(gid)["selected_seat"], 5)
        self.state(gid)
        time.sleep(0.3)
        self.assertEqual(self.peek(gid)["status"], "live")
        capture.current().last_poll = time.monotonic() - capture.IDLE_SECONDS - 1
        self.wait_peek(gid, "paused")
        paused = self.peek(gid)
        self.assertEqual(paused["selected_seat"], 5)
        self.assertEqual(paused["error"], capture.IDLE_ERROR)
        self.wait_marker(marker)
        marker.unlink()
        response, body = self.act("select", game_id=gid, seat=None)
        self.assertEqual(response.status_code, 200, body)
        self.assertIsNone(self.peek(gid)["selected_seat"])
        with db.lock:
            db.append_final(db.connect(), gid, "game", "混写")
        self.assertNotIn("混写", repr(self.state(gid)["segments"]))
        response, body = self.act("resume", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("座位", body["error"])
        self.act("select", game_id=gid, seat=5)
        response, body = self.act("resume", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(self.peek(gid)["status"], "live")
        response, body = self.act("next_round", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        stepped = self.peek(gid)
        self.assertEqual(stepped["status"], "paused")
        self.assertIsNone(stepped["selected_seat"])
        self.assertEqual(stepped["round"], 2)
        self.wait_marker(marker)
        marker.unlink()
        response, body = self.act("resume", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("座位", body["error"])
        self.act("select", game_id=gid, seat=3)
        response, body = self.act("resume", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(self.peek(gid)["status"], "live")
        self.assertEqual(self.peek(gid)["selected_seat"], 3)
        response, body = self.act("stop", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(self.peek(gid)["status"], "stopped")
        self.wait_marker(marker)
        response, body = self.act("new_game", my_seat=1)
        self.assertEqual(response.status_code, 200, body)

    def test_demo_real_engine(self):
        if not (MODEL / "test_wavs" / "0.wav").is_file():
            self.skipTest("wav missing")
        os.environ["NOTES_MODEL_DIR"] = str(MODEL)
        _response, body = self.act("new_game", my_seat=7)
        gid = body["game_id"]
        response, body = self.act("start_demo", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(self.peek(gid)["status"], "live")
        self.assertEqual(self.peek(gid)["selected_seat"], 1)
        self.assertEqual(self.peek(gid)["mode"], "demo")
        response, body = self.act("select", game_id=gid, seat=None)
        self.assertEqual(response.status_code, 400, body)
        self.assertIn("暂停", body["error"])
        time.sleep(0.2)
        t_pause = time.monotonic()
        response, body = self.act("pause", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        self.assertLess(time.monotonic() - t_pause, 1.5)
        self.assertEqual(self.peek(gid)["status"], "paused")
        self.assertEqual(self.peek(gid)["selected_seat"], 1)
        response, body = self.act("resume", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400, body)
        response, body = self.act("start", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400, body)
        self.act("select", game_id=gid, seat=None)
        self.assertIsNone(self.peek(gid)["selected_seat"])
        self.act("select", game_id=gid, seat=6)
        response, body = self.act("start_demo", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(self.peek(gid)["selected_seat"], 6)
        t0 = time.monotonic()
        done = self.wait_status(gid, "paused", timeout=15)
        elapsed = time.monotonic() - t0
        self.assertGreaterEqual(elapsed, 5.2)
        self.assertLessEqual(elapsed, 6.8)
        self.assertTrue(done["demo"])
        self.assertEqual(done["interim"], {"mic": "", "game": ""})
        mic = [item for item in done["segments"] if item["channel"] == "mic" and "感兴趣" in item["text"]]
        game = [item for item in done["segments"] if item["channel"] == "game" and "表现" in item["text"]]
        self.assertTrue(mic)
        self.assertTrue(game)
        self.assertTrue(all(item["seat"] == 7 for item in mic))
        self.assertTrue(all(item["seat"] == 6 for item in game))
        self.assertNotIn("表现", "".join(item["text"] for item in mic))
        self.assertNotIn("感兴趣", "".join(item["text"] for item in game))
        self.assertTrue(all(item["duration_ms"] is not None for item in mic + game))
        exported = self.client.get(f"/notes/export/?game_id={gid}")
        text = exported.content.decode()
        self.assertEqual(text.splitlines()[0], "演示")
        self.assertLess(text.find("游戏"), text.find("麦"))
        target = game[-1]
        response, body = self.act(
            "edit",
            game_id=gid,
            segment_id=target["id"],
            seat=8,
            text=target["text"],
            note="手记",
        )
        self.assertEqual(response.status_code, 200, body)
        self.assertIn("手记：手记", self.client.get(f"/notes/export/?game_id={gid}").content.decode())
        response, body = self.act("next_day", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        stepped = self.peek(gid)
        self.assertEqual(stepped["day"], 2)
        self.assertEqual(stepped["round"], 1)
        self.assertIsNone(stepped["selected_seat"])
        self.assertEqual(stepped["status"], "paused")
        response, body = self.act("stop", game_id=gid)
        self.assertEqual(response.status_code, 200, body)
        response, _body = self.act("start_demo", game_id=gid, consent=True)
        self.assertEqual(response.status_code, 400)

        _response, body = self.act("new_game", my_seat=1)
        other = body["game_id"]
        response, body = self.act("start_demo", game_id=other, consent=True)
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(self.peek(other)["selected_seat"], 2)
        response, body = self.act("stop", game_id=other)
        self.assertEqual(response.status_code, 200, body)
        os.environ["NOTES_MODEL_DIR"] = str(Path(self.tmp.name) / "missing-model")
        _response, body = self.act("new_game", my_seat=5)
        missing = body["game_id"]
        self.act("select", game_id=missing, seat=2)
        response, body = self.act("start_demo", game_id=missing, consent=True)
        self.assertEqual(response.status_code, 400, body)
        self.assertEqual(body["error"], "模型目录不存在")
        self.assertEqual(self.peek(missing)["status"], "idle")

    def test_ui_guards_and_launcher_command(self):
        page = self.client.get("/notes/")
        self.assertEqual(page.status_code, 200)
        html = page.content.decode("utf-8")
        self.assertIn("样音不播出", html)
        self.assertIn("一键开局", html)
        self.assertNotIn('id="consent"', html)
        self.assertNotIn('id="analysis-consent"', html)
        self.assertIn("采集中请先暂停再清空发言人", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

        launcher = ROOT / "启动发言笔记.command"
        self.assertTrue(launcher.is_file())
        self.assertTrue(os.access(launcher, os.X_OK))

        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            in_use = probe.connect_ex(("127.0.0.1", 18766)) == 0
        finally:
            probe.close()
        if in_use:
            self.skipTest("127.0.0.1:18766 already in use")

        work = Path(self.tmp.name) / "work"
        work.mkdir()
        venv_root = Path(sys.executable).parent.parent
        (work / ".venv").symlink_to(venv_root)
        for name in ("notes", "werewolf_game", "inference", "asr", "scripts", "manage.py"):
            (work / name).symlink_to(ROOT / name)
        copied = work / "启动发言笔记.command"
        shutil.copy2(launcher, copied)

        fake_bin = Path(self.tmp.name) / "bin"
        fake_bin.mkdir()
        open_log = Path(self.tmp.name) / "open.log"
        fake_open = fake_bin / "open"
        fake_open.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$1" >> "$NOTES_OPEN_LOG"\n',
            encoding="utf-8",
        )
        fake_open.chmod(0o755)

        srv_dir = Path(self.tmp.name) / "srv"
        env = os.environ.copy()
        env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"
        env["NOTES_DB"] = str(srv_dir / "history.sqlite3")
        env["NOTES_OPEN_LOG"] = str(open_log)

        proc = subprocess.Popen(
            [str(copied)],
            cwd=work,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if open_log.exists() and open_log.read_text(encoding="utf-8").strip():
                    break
                if proc.poll() is not None:
                    out, err = proc.communicate()
                    self.fail(f"launcher exited early ({proc.returncode}): {out}\n{err}")
                time.sleep(0.1)
            self.assertTrue(open_log.exists())
            lines = open_log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines, ["http://127.0.0.1:18766/notes/"])

            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open("http://127.0.0.1:18766/notes/", timeout=2) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("样音不播出", resp.read().decode("utf-8"))
            with opener.open("http://127.0.0.1:18766/notes/state/", timeout=2) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertIsNone(data["game"])
                self.assertEqual(data["games"], [])

            self.assertEqual(srv_dir.stat().st_mode & 0o077, 0)
            self.assertEqual((srv_dir / "history.sqlite3").stat().st_mode & 0o077, 0)
            self.assertFalse((work / "db.sqlite3").exists())
            self.assertEqual(_local_database_stats(), self.local_before)

            children = subprocess.run(
                ["pgrep", "-P", str(proc.pid)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(children.stdout.strip(), "")

            again = subprocess.run(
                [str(copied)],
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(
                open_log.read_text(encoding="utf-8").splitlines(),
                ["http://127.0.0.1:18766/notes/", "http://127.0.0.1:18766/notes/"],
            )
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            for pipe in (proc.stdout, proc.stderr):
                if pipe is not None:
                    pipe.close()

    def wait_status(self, game_id, status, timeout=15):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            last = self.state(game_id)
            if last["game"]["status"] == status:
                return last
            time.sleep(0.05)
        self.fail(last)

    def wait_peek(self, game_id, status, timeout=8):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            last = self.peek(game_id)
            if last and last["status"] == status:
                return last
            time.sleep(0.05)
        self.fail(last)

    def wait_marker(self, path, timeout=3):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if path.exists():
                return
            time.sleep(0.05)
        self.fail("stdin not closed")


if __name__ == "__main__":
    unittest.main()
