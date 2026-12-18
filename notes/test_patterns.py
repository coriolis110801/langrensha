"""虚构票型，用同一份快照核验提示引用。"""

from copy import deepcopy
import json
import unittest

from notes.deduce import build_prompt, parse_result
from notes.evidence import snapshot
from notes.patterns import analyze


def _vote(voter, target, day=1, number=1, kind="exile_vote"):
    return dict(day=day, kind=kind, round=number, voter=voter, target=target, tied=False)


def _data(*votes):
    return snapshot({"game": {"id": 1, "my_seat": 12}, "votes": list(votes)})


class PatternTests(unittest.TestCase):
    def test_two_voters_across_days_with_different_targets(self):
        data = _data(_vote(1, 3), _vote(2, 3), _vote(1, 7, 2), _vote(2, 7, 2))
        original = deepcopy(data)
        pair, = analyze(data)
        self.assertEqual(data, original)
        self.assertEqual(pair["seats"], [1, 2])
        self.assertEqual(pair["refs"], ["V1E1-1", "V1E1-2", "V2E1-1", "V2E1-2"])
        for term in ("放逐票", "同投", "第1天第1轮投3号", "第2天第1轮投7号"):
            self.assertIn(term, pair["detail"])

    def test_mutual_only_same_round_and_type(self):
        data = _data(_vote(1, 3), _vote(3, 1), _vote(2, 4),
                     _vote(4, 2, kind="sheriff_vote"), _vote(4, 2, 2), _vote(5, 5))
        row, = analyze(data)
        self.assertEqual(row["seats"], [1, 3])
        self.assertIn("互投", row["detail"])
        self.assertEqual(row["refs"], ["V1E1-1", "V1E1-3"])

    def test_change_only_adjacent_and_explicit_abstention(self):
        data = _data(_vote(4, 2), _vote(4, 6, number=2), _vote(4, 0, number=3),
                     _vote(4, 9, number=4), _vote(5, 3), _vote(5, 4, number=3),
                     _vote(6, 2), _vote(6, 7, number=2, kind="sheriff_vote"))
        a, b, c = analyze(data)
        self.assertIn("上轮弃票，本轮改投9号", a["detail"])
        self.assertIn("改为弃票", b["detail"])
        self.assertIn("第2轮重投", c["detail"])
        self.assertEqual(c["refs"], ["V1E1-4", "V1E2-4"])
        self.assertEqual(c["seats"], [2, 4, 6])
        self.assertNotIn(0, a["seats"] + b["seats"])

    def test_never_invent_shared_votes(self):
        once = _data(_vote(1, 3), _vote(2, 3))
        row, other = once["votes"]
        self.assertEqual(analyze({}), [])
        for extras in ([row, other], [dict(row, ref="Vx"), dict(other, ref="Vy")],
                       [dict(row, day=2, ref="Vx")],
                       _data(_vote(1, 0, 2), _vote(2, 0, 2))["votes"],
                       _data(_vote(1, 3, kind="sheriff_vote"), _vote(2, 3, kind="sheriff_vote"))["votes"],
                       _data(_vote(1, 3, 2), _vote(2, 3, 3))["votes"],
                       [dict(row, day=2, ref="Vx"), dict(other, day=2, ref="Vx")],
                       [dict(row, day=2, ref="Vx"), dict(other, day=2, ref="Vy"),
                        dict(other, day=2, ref="Vz", target=4)]):
            self.assertEqual(analyze({"votes": [row, other, *extras]}), [])
        self.assertEqual(analyze({"pending_ballots": [row, other]}), [])

    def test_invalid_record_and_ambiguous_reference(self):
        a, b = _data(_vote(2, 1), _vote(1, 2))["votes"]
        for bad in (None, {}, dict(b, day=None), dict(b, ref=a["ref"]), dict(b, voter=True),
                    dict(b, target=False), dict(b, kind="voting"), dict(b, ref="V<unsafe>")):
            self.assertEqual(analyze({"votes": [a, bad]}), [])

    def test_limited_stable_and_prompt_compatible(self):
        votes = [_vote(voter, 12, day) for day in range(1, 6) for voter in range(1, 11)]
        data = _data(*votes, _vote(11, 12, 5), _vote(12, 11, 5), _vote(1, 3, day=5, number=2))
        rows = analyze(data)
        data["votes"].reverse()
        self.assertEqual(analyze(data), rows)
        self.assertEqual(len(rows), 9)
        for term in ("同投", "互投", "改投"):
            self.assertTrue(any(term in row["detail"] for row in rows))
        self.assertIn("第5天", rows[0]["detail"])
        for row in rows:
            self.assertEqual(set(row), {"detail", "seats", "refs"})
            self.assertLessEqual(len(row["detail"]), 96)
            self.assertLessEqual(len(row["refs"]), 4)
        self.assertIn("同投", build_prompt(data, rows))
        response = dict(players=[], conflicts=[], relations=rows)
        self.assertEqual(parse_result(json.dumps(response), data), response)
