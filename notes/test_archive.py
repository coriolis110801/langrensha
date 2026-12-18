"""只在内存库中模拟投票、手工校对及发言。"""

import json
import os
import unittest
from unittest.mock import patch

from notes import capture, db, service, timeline
from notes.ballots import Ballot


def _vote(day=1, pairs=((3, 7),), *, number=1, kind="exile_vote", source="overview", tied=False):
    return Ballot(kind, day, number, pairs, source, tied)


def _notice(pairs=((3, 7),), **values):
    return _vote(None, pairs, source="announcement", **values)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        self.enterContext(patch.object(capture, "_session", None))
        db.reset()
        self.addCleanup(db.reset)
        self.req = 0
        self.gid = self.action("new_game", my_seat=4)["game_id"]

    def action(self, op, status=200, **payload):
        self.req += 1
        payload.setdefault("request_id", str(self.req))
        if op != "new_game":
            payload.setdefault("game_id", self.gid)
        code, body = service.handle(dict(payload, op=op))
        self.assertEqual(code, status, body)
        return json.loads(body)

    def state(self):
        return json.loads(service.state(self.gid))

    def save(self, *votes, **context):
        with db.lock, db.transaction(db.connect()):
            conn = db.connect()
            timeline.save_ballots(conn, self.gid, votes, context)
            self.assertTrue(conn.in_transaction)

    def test_independent_rounds_days_and_voters(self):
        rows = (_vote(kind="sheriff_vote", tied=True),
                _vote(number=2, kind="sheriff_vote", pairs=((3, 8),)),
                _vote(pairs=((3, 0), (5, 4))), _vote(2))
        self.save(*rows, day=9, round=3)
        self.save(*reversed(rows), day=11, round=6)
        state = self.state()
        self.assertEqual(len(state["votes"]), 5)
        self.assertEqual(state["pending_ballots"], [])
        self.assertEqual(len(state["players"]), 12)
        self.assertEqual([r["target"] for r in state["players"][2]["cast"]], [7, 8, 0, 7])
        self.assertEqual([r["day"] for r in state["players"][6]["received"]], [1, 2])
        self.assertEqual(sum(len(p["received"]) for p in state["players"]), 4)
        self.assertEqual(state["game"]["day"], 1)
        export = service.export_text(self.gid)
        for term in ("第1天 警长票 第1轮 平票", "第2轮（重投）", "弃票", "收到3号的票"):
            self.assertIn(term, export)

    def test_coverage_both_orders_no_mixed_days(self):
        rows = ((3, 7), (4, 8))
        self.save(_notice(rows), _notice(tuple(reversed(rows))))
        self.save(_vote(), _vote(2, ((4, 8),)))
        pending, = self.state()["pending_ballots"]
        self.assertEqual(pending["votes"], [[3, 7], [4, 8]])
        self.assertIsNone(pending["day"])
        self.save(_vote(1, ((4, 8),)), _notice(rows))
        self.assertEqual(self.state()["pending_ballots"], [])
        self.save(_notice(), day=5, current_day=5, current_banner="exile_vote")
        self.assertEqual(self.state()["pending_ballots"], [])
        self.assertEqual(len(self.state()["votes"]), 3)

    def test_only_trusted_current_context_and_no_replay_after_day_change(self):
        for day, banner in ((None, None), (3, "voting"), (3, "sheriff_vote"), (1, "exile_vote")):
            self.save(_notice(), current_day=day, current_banner=banner, phase="exile_vote", day=3)
        self.assertEqual(self.state()["votes"], [])
        self.save(_notice(), current_day=3, day=3, current_banner="exile_vote", round=6)
        self.assertEqual(self.state()["pending_ballots"], [])
        row, = self.state()["votes"]
        self.assertEqual((row["day"], row["round"]), (3, 1))
        self.save(_notice(), current_day=4, day=4, current_banner="exile_vote")
        self.assertEqual(self.state()["votes"], [row])
        self.save(_vote(2))
        self.assertEqual([r["day"] for r in self.state()["votes"]], [2])
        self.save(_notice(((4, 9),)), day=3)
        self.save(_notice(((4, 9),)), current_day=5, day=5, current_banner="exile_vote")
        self.assertEqual(len(self.state()["votes"]), 1)
        self.assertEqual(len(self.state()["pending_ballots"]), 1)

    def test_partial_history_blocks_current_assignment(self):
        self.save(_vote(1))
        self.save(_notice(((3, 7), (4, 8))), current_day=4, day=4, current_banner="exile_vote")
        self.assertEqual(len(self.state()["pending_ballots"]), 1)
        self.assertEqual([row["day"] for row in self.state()["votes"]], [1])
        self.save(_vote(1, ((4, 8),)))
        self.assertEqual(self.state()["pending_ballots"], [])

    def test_priority_and_conflict_resolution(self):
        first = _vote(source="announcement", pairs=((3, 5),))
        self.save(first, _vote(), first)
        self.assertEqual(self.state()["votes"][0]["target"], 7)
        pending, = self.state()["pending_ballots"]
        self.assertEqual(pending["votes"], [[3, 5]])
        self.action("resolve_ballot", pending_id=pending["id"], decision="dismiss")
        self.save(first)
        self.assertEqual(self.state()["pending_ballots"], [])
        self.save(_vote(pairs=((3, 8),)))
        self.assertEqual(self.state()["votes"][0]["target"], 7)
        pending, = self.state()["pending_ballots"]
        self.action("set_vote", day=1, kind="exile_vote", round=1, voter=3, target=8)
        self.save(_vote(pairs=((3, 8),)), _notice(((3, 8),)))
        self.assertEqual(self.state()["pending_ballots"], [])
        self.assertEqual(self.state()["votes"][0]["source"], "manual")

    def test_correction_and_clear_protected(self):
        values = dict(day=1, round=1, kind="exile_vote", voter=3, target=6, tied=False)
        self.action("set_vote", **values)
        self.save(_vote(tied=True))
        row, = self.state()["votes"]
        self.assertEqual((row["target"], row["tied"]), (6, False))
        pending, = self.state()["pending_ballots"]
        self.action("resolve_ballot", 400, pending_id=pending["id"], decision="accept", day=1, round=1)
        self.assertEqual(self.state()["votes"], [row])
        self.action("set_vote", **dict(values, target=None))
        self.save(_vote())
        self.assertEqual(self.state()["votes"], [])
        self.assertEqual(self.state()["players"][2]["cast"], [])
        self.assertEqual(len(self.state()["pending_ballots"]), 1)

    def test_unknown_round_manual_accept_and_game_isolation(self):
        reading = _notice(((4, 8),), number=None, tied=True)
        self.save(reading, day=4, current_day=4, current_banner="exile_vote", round=2)
        pending, = self.state()["pending_ballots"]
        self.assertIsNone(pending["round"])
        self.assertEqual(self.state()["votes"], [])
        other = self.action("new_game", my_seat=1)["game_id"]
        values = dict(pending_id=pending["id"], decision="accept", day=3, round=2)
        self.action("resolve_ballot", 404, game_id=other, **values)
        self.action("resolve_ballot", 400, **dict(values, day=True))
        self.action("resolve_ballot", 400, **dict(values, round=0))
        self.action("resolve_ballot", request_id="resolve", **values)
        self.action("resolve_ballot", request_id="resolve", **values)
        self.action("resolve_ballot", 404, **values)
        self.save(reading)
        self.assertEqual(self.state()["pending_ballots"], [])
        row, = self.state()["votes"]
        self.assertEqual((row["day"], row["round"], row["source"], row["tied"]),
                         (3, 2, "manual", True))
        self.assertEqual(json.loads(service.state(other))["votes"], [])

    def test_validation_idempotency_and_stopped_game(self):
        values = dict(day=1, round=1, kind="sheriff_vote", voter=4)
        self.action("set_vote", 400, **values)
        values["target"] = 0
        for bad in (dict(day=2), dict(day=True), dict(round=-1), dict(round=2**64), dict(kind=[]),
                    dict(kind="night"), dict(voter=False), dict(target=13), dict(target=False),
                    dict(voter=0), dict(tied="false")):
            self.action("set_vote", 400, **dict(values, **bad))
        self.assertEqual(self.state()["votes"], [])
        self.action("stop")
        self.action("set_vote", request_id="manual", **values)
        self.action("set_vote", request_id="manual", **values)
        self.action("set_vote", 409, request_id="manual", **dict(values, target=1))
        self.assertEqual(self.state()["votes"][0]["target"], 0)

    def test_rollback_and_reinstall(self):
        with db.lock:
            conn = db.connect()
            with self.assertRaises(RuntimeError), db.transaction(conn):
                timeline.save_ballots(conn, self.gid, (_vote(5), _notice(((1, 8),))), {})
                raise RuntimeError
            db._schema(conn)
        self.assertEqual(self.state()["votes"], [])
        self.assertEqual(self.state()["pending_ballots"], [])

    def test_legacy_unknown_seat_and_export_timezone(self):
        with db.lock, db.transaction(db.connect()):
            conn = db.connect()
            conn.execute("""
                INSERT INTO segments (game_id,day,"round",seq,channel,seat,start_ms,end_ms,duration_ms,text)
                VALUES (?,1,1,1,'game',0,0,1000,1000,'未绑定旧稿')""", (self.gid,))
            conn.execute("""
                INSERT INTO observations(game_id,day,"round",phase,seat,start_ms,last_ms,end_ms)
                VALUES (?,1,1,'day',1,1000,2345,2345)""", (self.gid,))
        self.assertEqual(self.state()["players"][-1]["speeches"], [])
        with patch("notes.archive.open", side_effect=OSError):
            export = service.export_text(self.gid)
        self.assertIn("未绑定旧稿", export)
        self.assertIn("00:00:01.000–00:00:02.345 UTC+0000 1345毫秒", export)

    def test_speeches_notes_and_unrecorded_time(self):
        with db.lock, db.transaction(db.connect()):
            conn = db.connect()
            game = dict(db.get_game(conn, self.gid), phase="day", selected_seat=6)
            db.open_turn(conn, game, 1000)
            db.append_final(conn, self.gid, "mic", "本人稿")
            db.append_final(conn, self.gid, "game", "现场稿")
            db.close_open(conn, self.gid, 2400)
            ctx = timeline.Context.current(game)
            timeline.observe(conn, self.gid, ctx, 6, 1100)
            timeline.close(conn, self.gid, 2000)
            timeline.observe(conn, self.gid, ctx, 6, 5000)
            timeline.close(conn, self.gid, 7200)
            db.open_turn(conn, dict(game, selected_seat=None), 8000)
            conn.execute("UPDATE segments SET note='只写手记' WHERE start_ms=8000")
            db.close_open(conn, self.gid, 8400)
            db._schema(conn)
        self.save(_notice())
        state = self.state()
        self.assertEqual(len(state["timeline"]), 2)
        me = state["players"][3]["speeches"]
        self.assertEqual([r["text"] for r in me], ["本人稿", ""])
        self.assertEqual(me[1]["note"], "只写手记")
        game, observer = state["players"][5]["speeches"]
        self.assertEqual((game["phase"], game["text"]), ("day", "现场稿"))
        self.assertEqual((observer["channel"], observer["duration_ms"]), ("observation", 2200))
        self.action("edit", segment_id=game["id"], note="补充手记")
        export = service.export_text(self.gid)
        self.assertEqual(export.count("现场稿"), 1)
        for term in ("4号（我）", "仅观察", "本人稿", "补充手记", "只写手记", "待核对", "3号→7号"):
            self.assertIn(term, export)
