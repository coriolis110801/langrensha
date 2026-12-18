"""只在内存笔记库核对手动说法，禁用真实采集。"""

import json
import os
import unittest
from unittest.mock import patch

from notes import boards, capture, db, service


MIRROR = "镜隐迷踪"
MERCHANT = "奇迹商人"
CHECK = dict(kind="mirror", speaker=3, night=1, target=6, role="女巫")
GIFT = dict(kind="gift", speaker=1, merchant=1, lucky=8, night=2, skill="查验", usage="未透露")
ROLE = dict(kind="role", speaker=6, role="女巫")


class ClaimTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        self.enterContext(patch.object(capture, "_session", None))
        db.reset()
        self.addCleanup(db.reset)
        self.addCleanup(service.speaker._clear)
        self.request = 0
        self.gid = self.action("new_game", my_seat=10)["game_id"]

    def action(self, op, status=200, **payload):
        self.request += 1
        payload.setdefault("request_id", str(self.request))
        if op != "new_game":
            payload.setdefault("game_id", self.gid)
        if op.endswith("_claim"):
            payload.setdefault("board", MIRROR)
        code, body = service.handle(dict(payload, op=op))
        self.assertEqual(code, status, (payload, body))
        return json.loads(body)

    def state(self):
        return json.loads(service.state(self.gid))

    def test_disabled_auto_manual_and_hidden_board(self):
        before = self.state()
        self.assertEqual(before["claims"], [])
        self.assertEqual(before["warnings"], [])
        self.assertNotIn("claim_ids", before["players"][0])
        self.action("add_claim", 409, claim=CHECK)
        with db.lock, db.transaction(db.connect()):
            boards.confirm(db.connect(), self.gid, "unsupported")
        self.action("add_claim", 409, claim=CHECK)
        self.action("set_board", name=None)
        with db.lock, db.transaction(db.connect()):
            boards.confirm(db.connect(), self.gid, MIRROR)
            db._schema(db.connect())
        self.action("add_claim", claim=dict(CHECK, note="旧板笔记"))
        old, = self.state()["claims"]
        self.action("set_board", name=MERCHANT)
        self.action("add_claim", 409, claim=ROLE)
        self.action("withdraw_claim", 409, id=old["id"], rev=1)
        self.action("withdraw_claim", 404, board=MERCHANT, id=old["id"], rev=1)
        self.assertEqual(self.state()["players"], before["players"])
        self.assertNotIn("旧板笔记", service.export_text(self.gid))
        self.action("add_claim", board=MERCHANT, claim=GIFT)
        self.action("set_board", name=None)
        self.assertEqual(self.state()["claims"], [])
        self.action("set_board", name=MIRROR)
        self.assertEqual(self.state()["claims"], [old])

    def test_stopped_history_other_game_and_revision_replay(self):
        self.action("stop")
        other = self.action("new_game", my_seat=9)["game_id"]
        self.action("set_board", name=MIRROR, game_id=other)
        self.action("set_board", name=MIRROR)
        self.action("add_claim", game_id=other, claim=ROLE)
        with patch.object(db, "now_ms", return_value=1234):
            self.action("add_claim", request_id="first", claim=CHECK)
        self.action("add_claim", request_id="first", claim=CHECK)
        self.action("add_claim", 409, request_id="first", claim=ROLE)
        first, = self.state()["claims"]
        key = dict(id=first["id"], rev=1)
        self.action("withdraw_claim", 404, game_id=other, **key)
        self.action("edit_claim", 404, game_id=999, claim=CHECK, **key)
        updated = dict(CHECK, target=7, note="改为七号")
        self.action("edit_claim", request_id="edit", claim=updated, **key)
        self.action("edit_claim", request_id="edit", claim=updated, **key)
        self.action("edit_claim", 409, claim=CHECK, **key)
        self.action("withdraw_claim", 409, **key)
        state = self.state()
        second, = state["claims"]
        self.assertEqual((second["created_ms"], second["rev"], second["claim"]), (1234, 2, updated))
        self.assertEqual(state["players"][5]["claim_ids"], [])
        for n in (3, 7):
            self.assertEqual(state["players"][n-1]["claim_ids"], [first["id"]])
        self.action("withdraw_claim", id=first["id"], rev=2, request_id="undo")
        self.action("withdraw_claim", id=first["id"], rev=2, request_id="undo")
        self.action("edit_claim", 409, id=first["id"], rev=3, claim=ROLE)
        self.action("withdraw_claim", 409, id=first["id"], rev=3)
        state = self.state()
        last, = state["claims"]
        self.assertTrue(last["withdrawn"])
        self.assertEqual((last["rev"], last["claim"]), (3, updated))
        self.assertEqual([old["claim"] for old in last["history"]], [CHECK, updated])
        self.assertNotIn("history", last["history"][0])
        self.assertNotIn("claim_ids", state["players"][2])
        self.assertEqual(json.loads(service.state(other))["claims"][0]["claim"], ROLE)
        text = service.export_text(self.gid)
        for word in ("已撤回", "改为七号", "6号为女巫", "第1夜", "修订与撤回历史"):
            self.assertIn(word, text)

    def test_mirror_unique_roles_and_repeated_seat(self):
        self.action("set_board", name=MIRROR)
        for item in (CHECK, dict(CHECK, speaker=9), ROLE, dict(ROLE, role="平民"),
                     dict(ROLE, role="平民", speaker=5)):
            self.action("add_claim", claim=item)
        self.assertEqual(self.state()["warnings"], [])
        self.action("add_claim", claim=dict(ROLE, speaker=4))
        state = self.state()
        ids = [row["id"] for row in state["claims"]]
        warning, = state["warnings"]
        self.assertEqual(warning["claim_ids"], ids[:3] + ids[-1:])
        self.assertIn("女巫", warning["message"])
        text = service.export_text(self.gid)
        for word in ("玩家说法", "待验证", "觉醒隐狼", "模仿", "不能直接认好", "核对"):
            self.assertIn(word, text)
        self.action("withdraw_claim", id=ids[-1], rev=1)
        self.assertEqual(self.state()["warnings"], [])

    def test_gift_directions_unknown_details_and_disagreements(self):
        self.action("set_board", name=MERCHANT)
        used = dict(GIFT, speaker=8, usage="已用", target=12, use_night=3, result="狼人")
        for item in (GIFT, used, dict(GIFT, usage="已用")):
            self.action("add_claim", board=MERCHANT, claim=item)
        state = self.state()
        self.assertEqual(state["warnings"], [])
        ids = [row["id"] for row in state["claims"]]
        for seat in (1, 8):
            self.assertEqual(state["players"][seat-1]["claim_ids"], ids)
        self.assertEqual(state["players"][11]["claim_ids"], ids[1:2])
        text = service.export_text(self.gid)
        for word in ("第2夜", "商人1号 → 幸运儿8号", "第3夜使用", "12号", "狼人", "未透露"):
            self.assertIn(word, text)
        self.action("add_claim", board=MERCHANT, claim=dict(
            used, speaker=1, use_night=4, target=10, result="好人"))
        warnings = self.state()["warnings"]
        self.assertEqual(len(warnings), 3)
        for warning in warnings:
            self.assertEqual(warning["claim_ids"], [ids[1], self.state()["claims"][-1]["id"]])
        for item in (dict(GIFT, usage="未用"), dict(GIFT, skill="守护", night=3),
                     dict(GIFT, skill="毒药", lucky=5), dict(ROLE, role="猎人")):
            self.action("add_claim", board=MERCHANT, claim=item)
        messages = "".join(warning["message"] for warning in self.state()["warnings"])
        for word in ("整局只能赠送一次", "使用情况", "本板无猎人"):
            self.assertIn(word, messages)

    def test_input_boundaries_and_atomic_rollback(self):
        self.action("set_board", name=MIRROR)
        for extra in (dict(game_id=2**80), dict(game_id=True), dict(board=[]), dict(rev=1)):
            self.action("add_claim", 400, claim=ROLE, **extra)
        for item in (None, [], GIFT, dict(CHECK, target=True), dict(CHECK, speaker=0),
                     dict(CHECK, night=False), dict(CHECK, night=0), dict(CHECK, role=[]),
                     dict(CHECK, role="好人"), dict(ROLE, note=1), dict(ROLE, target=6)):
            self.action("add_claim", 400, claim=item)
        for cid, rev in ((True, 1), (1, True), (2**80, 1), (1, 0)):
            self.action("withdraw_claim", 400, id=cid, rev=rev)
        with patch.object(db, "insert_action", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.action("add_claim", claim=CHECK)
        self.assertEqual(self.state()["claims"], [])
        self.action("set_board", name=MERCHANT)
        used = dict(GIFT, usage="已用")
        for item in (CHECK, dict(GIFT, merchant=8), dict(GIFT, speaker=2), dict(GIFT, lucky=13),
                     dict(GIFT, night=True), dict(GIFT, skill="验人"), dict(GIFT, target=3),
                     dict(GIFT, usage="未用", use_night=3), dict(used, use_night=1),
                     dict(used, result="女巫"), dict(used, target=False),
                     dict(used, skill="毒药", result="好人")):
            self.action("add_claim", 400, board=MERCHANT, claim=item)
        self.assertEqual(self.state()["claims"], [])
