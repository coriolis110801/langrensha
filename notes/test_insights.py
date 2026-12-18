"""Django + 临时库 + 模拟网关，禁止外部连接和音频输入。"""

import json
import os
import threading
import time
import unittest
from unittest.mock import patch

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "werewolf_game.settings")
django.setup()

from django.test import Client

from notes import capture, db, deduce, insights, minimax, service


_URL = "/notes/analysis/"


def _player(seat, score, *refs):
    return dict(seat=seat, score=score, refs=refs, summary="口述待核对",
                reason="投向有差异", counter="可能记错")


def _result():
    players = [_player(11, None, "V1E1-11"), _player(3, 30, "V1E1-3"),
               _player(7, 81, "V1E1-7"), _player(12, 100, "S9")]
    return json.dumps(dict(
        players=players, conflicts=[dict(seats=[7], detail="口述与实投不符", refs=["S2", "V1E1-7"])],
        relations=[dict(seats=[7, 11], detail="两轮同投",
                        refs=["V1E1-7", "V1E1-11", "V2E1-7", "V2E1-11"])]))


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.enterContext(patch.object(capture, "_session", None))
        self.enterContext(patch.object(capture, "begin", side_effect=AssertionError))
        self.enterContext(patch.object(capture, "touch", side_effect=AssertionError))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError))
        self.gateway = self.enterContext(patch.object(minimax, "infer", return_value=_result()))
        self.now = 100
        self.enterContext(patch.object(insights, "monotonic", side_effect=lambda: self.now))
        self.manager = self.enterContext(patch.object(insights, "manager", insights.Insights()))
        self.addCleanup(self.wait)
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        self.client.get("/notes/")
        self.header = dict(HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)
        self.req = 0
        self.gid = self.action("new_game", my_seat=4)["game_id"]

    def action(self, op, **values):
        self.req += 1
        if op != "new_game":
            values["game_id"] = self.gid
        resp = self.client.post("/notes/action/", dict(op=op, request_id=str(self.req), **values),
                                content_type="application/json", **self.header)
        self.assertEqual(resp.status_code, 200, resp.content[:100])
        return resp.json()

    def post(self, op, status=200, **values):
        resp = self.client.post(_URL, dict(values, op=op), content_type="application/json", **self.header)
        self.assertEqual(resp.status_code, status, resp.content[:100])
        self.assertIn("no-store", resp["Cache-Control"])
        self.assertEqual(resp.json()["ok"], status == 200)
        return resp.json()

    def enable(self):
        result = self.post("enable", game_id=self.gid, consent=True)
        self.assertEqual(result["status"], "idle")
        return dict(game_id=self.gid, token=result["token"])

    def vote(self, target=9, voter=7):
        self.action("set_vote", day=1, kind="exile_vote", round=1, voter=voter, target=target)

    def wait(self):
        until = time.monotonic() + 3
        while self.manager._active is not None and time.monotonic() < until:
            time.sleep(.002)
        self.assertIsNone(self.manager._active)

    def block(self):
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(prompt):
            entered.set()
            if not release.wait(3):
                raise AssertionError
            return _result()

        self.gateway.side_effect = delayed
        return entered, release

    def test_localhost_csrf_and_exact_payload(self):
        self.assertEqual(self.client.get(_URL).status_code, 405)
        self.assertEqual(self.client.post(_URL, {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.post(_URL, {}, content_type="application/json",
                                         REMOTE_ADDR="192.0.2.1", **self.header).status_code, 403)
        for raw in ("[", "null", "[]"):
            self.assertEqual(self.client.post(_URL, raw, content_type="application/json",
                                             **self.header).status_code, 400)
        self.post("enable", 400, game_id=self.gid)
        self.post("enable", 400, game_id=self.gid, consent=1)
        self.post("enable", 400, game_id=self.gid, consent=True, prompt="外部指令")
        self.post("demo", 400, game_id=self.gid)
        self.post("poll", 400, game_id=self.gid)
        auth = self.enable()
        self.post("poll", 400, **auth, snapshot={})
        self.post("poll", 409, **dict(auth, token="别页"))
        self.post("poll", 409, **dict(auth, game_id=self.gid + 1))
        self.assertEqual(self.post("poll", **auth)["status"], "empty")
        self.gateway.assert_not_called()

    def test_demo_is_independent_and_has_checked_references(self):
        self.vote(8)
        with patch.object(db, "connect", side_effect=AssertionError):
            demo = self.post("demo")
            self.assertTrue(demo["demo"])
            self.assertIsNone(demo["game_id"])
            self.gateway.assert_not_called()
            auth = {"token": demo["token"]}
            self.assertEqual(self.post("poll", **auth)["status"], "running")
            self.wait()
            body = self.post("poll", **auth)
            self.assertNotIn("token", body)
            self.assertEqual(body["status"], "ready")
            self.assertIsInstance(body["updated_ms"], int)
            self.assertEqual([p["seat"] for p in body["players"]], [7, 3, 11])
            self.assertIsNone(body["players"][-1]["score"])
            self.assertFalse(body["stale"])
            self.assertIn("我昨天放逐投的是3号", body["references"]["S2"]["text"])
            self.assertIn("7号 → 9号", body["references"]["V1E1-7"]["text"])
            for key in ("players", "conflicts", "relations", "patterns"):
                self.assertTrue(body[key])
                for item in body[key]:
                    self.assertTrue(set(item["refs"]) <= body["references"].keys())
            self.assertIn("两轮同投", body["patterns"][0]["detail"])
            payload = json.loads(self.gateway.call_args.args[0].splitlines()[-2])
            self.assertEqual(payload["snapshot"], insights.demo_snapshot())
            self.post("disable", **auth)
            self.post("poll", 409, **auth)
            self.gateway.assert_called_once()

    def test_only_completed_evidence_edits_and_corrections(self):
        auth = self.enable()
        with db.lock, db.transaction(db.connect()):
            conn = db.connect()
            game = dict(db.get_game(conn, self.gid), selected_seat=7)
            db.open_turn(conn, game, 1000)
            db.append_final(conn, self.gid, "game", "准备投3号。电话13900001111")
        self.assertEqual(self.post("poll", **auth)["status"], "empty")
        self.gateway.assert_not_called()
        with db.lock, db.transaction(db.connect()):
            db.close_open(conn, self.gid, 1200)
        self.post("poll", **auth)
        self.wait()
        first = self.post("poll", **auth)
        self.assertEqual(first["status"], "ready")
        self.assertNotIn("13900001111", json.dumps(first, ensure_ascii=False))
        self.assertNotIn("13900001111", self.gateway.call_args.args[0])
        self.action("edit", segment_id=2, note="只供自己看的文字")
        self.now += 20
        self.assertEqual(self.post("poll", **auth)["status"], "ready")
        self.gateway.assert_called_once()
        self.action("edit", segment_id=2, text="改为投9号")
        self.assertIsNone(self.post("poll", **auth)["updated_ms"])
        self.wait()
        self.assertIn("改为投9号", self.gateway.call_args.args[0])
        self.assertNotIn("只供自己看的文字", self.gateway.call_args.args[0])
        self.action("set_board", name="镜隐迷踪")
        self.action("add_claim", board="镜隐迷踪", claim=dict(kind="role", speaker=7, role="女巫"))
        self.assertEqual(self.post("poll", **auth)["status"], "waiting")
        self.now += 16
        self.post("poll", **auth)
        self.wait()
        self.assertEqual(self.post("poll", **auth)["references"]["C1"]["source"], "claim")
        self.action("withdraw_claim", board="镜隐迷踪", id=1, rev=1)
        body = self.post("poll", **auth)
        self.assertNotIn("C1", body["references"])
        self.assertIsNone(body["updated_ms"])

    def test_single_flight_merges_additions_without_blocking_actions(self):
        auth = self.enable()
        self.vote()
        entered, release = self.block()
        self.post("poll", **auth)
        self.assertTrue(entered.wait(1))
        for lock in (db.lock, service._action_lock):
            self.assertTrue(lock.acquire(blocking=False))
            lock.release()
        self.vote(target=9, voter=11)
        self.post("poll", **auth)
        self.vote(target=7, voter=3)
        self.assertEqual(self.post("poll", **auth)["status"], "running")
        self.gateway.assert_called_once()
        release.set()
        self.wait()
        body = self.post("poll", **auth)
        self.assertEqual(body["status"], "waiting")
        self.assertTrue(body["stale"])
        self.assertEqual([p["seat"] for p in body["players"]], [7])
        self.assertIsNotNone(body["updated_ms"])
        self.now += 15
        self.post("poll", **auth)
        self.wait()
        result = self.post("poll", **auth)
        self.assertEqual([p["seat"] for p in result["players"]], [7, 3, 11])
        self.assertFalse(result["stale"])
        self.assertEqual(self.gateway.call_count, 2)

    def test_outdated_vote_no_longer_displayed(self):
        self.vote()
        auth = self.enable()
        entered, release = self.block()
        self.post("poll", **auth)
        self.assertTrue(entered.wait(1))
        self.vote(8)
        release.set()
        self.wait()
        body = self.post("poll", **auth)
        self.assertEqual(body["status"], "waiting")
        self.assertIsNone(body["updated_ms"])
        self.assertIn("7号 → 8号", body["references"]["V1E1-7"]["text"])

    def test_error_stops_automatic_retries_and_does_not_disclose_model_text(self):
        auth = {"token": self.post("demo")["token"]}
        self.gateway.side_effect = minimax.MiniMaxError("超时，绝密内容")
        self.post("poll", **auth)
        self.wait()
        self.now += 20
        for _ in range(3):
            body = self.post("poll", **auth)
            self.assertEqual(body["status"], "error")
            self.assertIn("超时", body["error"])
            self.assertNotIn("绝密", str(body))
            self.assertTrue(body["patterns"])
        self.gateway.assert_called_once()
        self.gateway.side_effect = None
        self.gateway.return_value = "<think>绝密内容</think>"
        self.post("refresh", **auth)
        self.wait()
        body = self.post("poll", **auth)
        self.assertEqual(body["status"], "error")
        self.assertNotIn("绝密", str(body))
        self.assertEqual(self.gateway.call_count, 2)

    def test_replaced_disabled_expired_and_previous_game(self):
        self.vote()
        auth = self.enable()
        entered, release = self.block()
        self.post("poll", **auth)
        self.assertTrue(entered.wait(1))
        new = self.enable()
        self.assertNotEqual(auth, new)
        self.post("poll", 409, **auth)
        release.set()
        self.wait()
        self.assertIsNone(self.post("poll", **new)["updated_ms"])
        self.assertEqual(self.post("disable", **new)["status"], "disabled")
        self.post("poll", 409, **new)
        auth = self.enable()
        self.now += 121
        self.post("poll", 409, **auth)
        auth = self.enable()
        self.action("stop")
        self.post("poll", 409, **auth)
        self.action("new_game", my_seat=4)
        self.post("enable", 409, game_id=self.gid, consent=True)
        self.gateway.assert_called_once()

    def test_large_game_window_shift_preserves_previous_valid_result(self):
        self.vote()
        with db.lock, db.transaction(db.connect()):
            conn = db.connect()
            conn.executemany("""
                INSERT INTO segments(game_id, day, "round", seq, channel, seat, start_ms, end_ms, text)
                VALUES (?,1,1,?,'game',7,1,2,?)""",
                             ((self.gid, i, "模拟发言" * 300) for i in range(22)))
        auth = self.enable()
        entered, release = self.block()
        self.post("poll", **auth)
        self.assertTrue(entered.wait(2))
        with db.lock, db.transaction(db.connect()):
            db.connect().execute("""
                INSERT INTO segments(game_id, day, "round", seq, channel, seat, start_ms, end_ms, text)
                VALUES (?,1,1,23,'game',7,2,3,'追加的发言')""", (self.gid,))
        release.set()
        self.wait()
        body = self.post("poll", **auth)
        self.assertTrue(body["truncated"])
        self.assertTrue(body["stale"])
        self.assertEqual([r["seat"] for r in body["players"]], [7])
        self.assertIn("V1E1-7", body["references"])

    def test_game_ends_during_preflight(self):
        self.vote()
        auth = self.enable()
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        compute = insights.patterns.analyze

        def delay(data):
            if entered.is_set():
                return compute(data)
            entered.set()
            release.wait(3)
            return compute(data)

        with patch.object(insights.patterns, "analyze",
                          side_effect=lambda data: compute(data) if threading.current_thread() is threading.main_thread()
                          else delay(data)):
            self.post("poll", **auth)
            self.assertTrue(entered.wait(1))
            self.action("stop")
            release.set()
            self.wait()
        self.gateway.assert_not_called()

    def test_disabled_before_send_cancels_pending_call(self):
        self.vote()
        auth = self.enable()
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def hold(*args):
            entered.set()
            release.wait(3)
            return "模拟提示"

        with patch.object(deduce, "build_prompt", side_effect=hold):
            self.post("poll", **auth)
            self.assertTrue(entered.wait(1))
            self.post("disable", **auth)
            release.set()
            self.wait()
        self.gateway.assert_not_called()
