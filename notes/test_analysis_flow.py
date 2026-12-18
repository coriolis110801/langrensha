"""本机 Django 请求到网关返回值的离线联调，仅写内存库。"""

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

from notes import capture, db, insights, minimax, timeline
from notes.ballots import Ballot


def _reply(summary="口述与票型不符", ref="S2", *, corrected=False):
    player = dict(seat=7, score=75, summary=summary, reason="核对投向", counter="可能记错",
                  refs=[ref, "V1E1-7"])
    report = dict(players=[dict(player, seat=5, refs=["S999"]), player],
                  positions=[dict(seat=7, view=summary, refs=[ref])],
                  story=[dict(kind="推测", detail=summary, refs=[ref])],
                  conflicts=[] if corrected else [
                      dict(seats=[7], detail=summary, refs=["S2", "V1E1-7", "C1"])],
                  relations=[] if corrected else [
                      dict(seats=[7, 11], detail="首日同投9号", refs=["V1E1-7", "V1E1-11"])])
    return 0, json.dumps(dict(ok=True, transport="gateway", provider="minimax-portal",
                              model="MiniMax-M4", outputs=[{"text": json.dumps(report)}])).encode()


class AnalysisFlowTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.enterContext(patch.object(capture, "_session", None))
        for method in ("notes.capture.begin", "notes.capture.touch", "subprocess.Popen"):
            guard = self.enterContext(patch(method, side_effect=AssertionError))
            self.addCleanup(guard.assert_not_called)
        # 只替换 SSH 收发，仍经 infer 校验网关、提供商、模型和正文。
        self.gateway = self.enterContext(patch.object(minimax, "_request", return_value=_reply()))
        self.now = 100
        self.enterContext(patch.object(insights, "monotonic", side_effect=lambda: self.now))
        self.manager = self.enterContext(patch.object(insights, "manager", insights.Insights()))
        self.addCleanup(self.wait)
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        self.client.get("/notes/")
        self.csrf = self.client.cookies["csrftoken"].value
        self.seq = 0
        self.gid = self.action("new_game", my_seat=4)["game_id"]

    def post(self, route, status=200, **payload):
        response = self.client.post(f"/notes/{route}/", payload, content_type="application/json",
                                    HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, status)
        return response.json()

    def action(self, op, **fields):
        self.seq += 1
        if op != "new_game":
            fields["game_id"] = self.gid
        return self.post("action", op=op, request_id=str(self.seq), **fields)

    def enable(self):
        body = self.post("analysis", op="enable", game_id=self.gid, consent=True)
        self.assertEqual(body["status"], "idle")
        self.token = body["token"]

    def poll(self, status=200):
        return self.post("analysis", status, op="poll", game_id=self.gid, token=self.token)

    def wait(self):
        end = time.monotonic() + 3
        while self.manager._active is not None and time.monotonic() < end:
            time.sleep(.002)
        self.assertIsNone(self.manager._active)

    def add_speech(self, day, text):
        with db.lock, db.transaction(db.connect()):
            conn = db.connect()
            game = dict(db.get_game(conn, self.gid), day=day, phase="day", selected_seat=7)
            db.open_turn(conn, game, 1000 * day)
            db.append_final(conn, self.gid, "mic", "我先听。" if day == 1 else "")
            db.append_final(conn, self.gid, "game", text)
            db.close_open(conn, self.gid, 1000 * day + 500)

    def test_consent_to_gateway_then_correct_withdraw_and_append(self):
        self.action("set_board", name="镜隐迷踪")
        self.action("add_claim", board="镜隐迷踪",
                    claim=dict(kind="role", speaker=7, role="女巫", note="私下说法备注"))
        self.add_speech(1, "我投了3号。联系13900001234")
        self.action("edit", segment_id=2, note="私下手记")
        with db.lock, db.transaction(db.connect()):
            db.interims[self.gid]["game"] = "未完成临时文字"
            timeline.save_ballots(db.connect(), self.gid, (
                Ballot("exile_vote", None, 1, ((1, 6),), "announcement", False),), {})
        for day, target in ((1, 9), (2, 3)):
            for voter in (7, 11):
                self.action("set_vote", day=day, round=1, kind="exile_vote", voter=voter, target=target)
        self.post("analysis", 400, op="enable", game_id=self.gid, consent=False)
        self.enable()
        self.gateway.assert_not_called()
        self.assertEqual(self.poll()["status"], "running")
        self.wait()
        body = self.poll()
        self.assertEqual(body["status"], "ready")
        self.assertEqual([p["seat"] for p in body["players"]], [7])
        self.assertEqual(body["situation"]["positions"][0]["seat"], 7)
        for key in ("patterns", "players", "conflicts", "relations"):
            self.assertTrue(body[key])
            for item in body[key]:
                self.assertTrue(set(item["refs"]) <= body["references"].keys())
        self.assertIn("两轮同投", body["patterns"][0]["detail"])
        prompt = self.gateway.call_args.args[0].decode()
        payload = json.loads(prompt.splitlines()[-2])
        data = payload["snapshot"]
        self.assertEqual(data["board"]["name"], "镜隐迷踪")
        self.assertEqual(len(data["votes"]), 4)
        self.assertEqual(data["speeches"][0]["seat"], 4)
        self.assertEqual(data["claims"], [dict(ref="C1", kind="role", speaker=7, role="女巫")])
        self.assertEqual(payload["patterns"], body["patterns"])
        for hidden in ("私下手记", "私下说法备注", "13900001234", "未完成临时文字", self.token):
            self.assertNotIn(hidden, prompt + str(body))

        self.action("set_vote", day=1, round=1, kind="exile_vote", voter=7, target=3)
        self.action("withdraw_claim", board="镜隐迷踪", id=1, rev=1)
        waiting = self.poll()
        self.assertEqual(waiting["status"], "waiting")
        self.assertFalse(waiting["patterns"] or waiting["players"] or waiting["conflicts"])
        self.assertNotIn("C1", waiting["references"])
        self.assertFalse(waiting.get("situation"))
        self.assertIn("7号 → 3号", waiting["references"]["V1E1-7"]["text"])
        self.gateway.return_value = _reply("投向已核对", corrected=True)
        self.now += 15
        self.assertEqual(self.poll()["status"], "running")
        self.wait()
        self.assertEqual(self.poll()["players"][0]["summary"], "投向已核对")
        self.add_speech(2, "我补充第二天的发言。")
        previous = self.poll()
        self.assertTrue(previous["stale"])
        self.assertEqual(previous["situation"]["story"][0]["detail"], "投向已核对")
        self.gateway.return_value = _reply("已补第二天", ref="S4", corrected=True)
        self.now += 15
        self.poll()
        self.wait()
        updated = self.poll()
        self.assertEqual(updated["status"], "ready")
        self.assertFalse(updated["stale"])
        self.assertIn("S4", updated["players"][0]["refs"])
        self.assertEqual(updated["situation"]["story"][0]["refs"], ["S4"])
        self.assertIn("我补充第二天", updated["references"]["S4"]["text"])
        self.assertEqual(self.gateway.call_count, 3)

    def test_disabled_during_request_and_wrong_gateway(self):
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def delayed(*args):
            entered.set()
            release.wait(3)
            return _reply("旧会话返回")

        self.gateway.side_effect = delayed
        self.add_speech(1, "我听了发言。")
        self.enable()
        self.poll()
        self.assertTrue(entered.wait(2))
        self.post("analysis", op="disable", token=self.token, game_id=self.gid)
        self.poll(409)
        self.enable()
        release.set()
        self.wait()
        self.assertFalse(self.poll()["players"])
        self.gateway.side_effect = None
        self.gateway.return_value = (0, _reply()[1].replace(b"MiniMax-M4", b"other-model"))
        self.now += 15
        self.poll()
        self.wait()
        body = self.poll()
        self.assertEqual(body["status"], "error")
        self.assertNotIn("other-model", str(body))
        self.assertFalse(body["players"])
        self.action("stop")
        self.poll(409)
