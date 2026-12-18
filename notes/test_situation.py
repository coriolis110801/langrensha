"""虚构战况，验证证据边界和单次分析返回。"""

import json
import unittest

from notes.deduce import parse_result
from notes.evidence import snapshot
from notes.test_evidence import _claim, _speech, _state, _vote


def _report(data, **extra):
    return parse_result(json.dumps(dict(players=[], conflicts=[], relations=[], **extra)), data)


class SituationTests(unittest.TestCase):
    def setUp(self):
        self.data = snapshot(_state(
            segments=[_speech(text="我是魔镜少女，验了5号平民，我先保3号。"),
                      _speech(2, round=2, text="站4号，认好5号。我怀疑3号、8号，我打算投3号。"),
                      _speech(3, seat=3, text="我才是魔镜少女。怀疑2号。"),
                      _speech(4, seat=5, text="我认好2号。")],
            votes=[_vote(voter=2, target=8, round=2), _vote(voter=7, target=8)],
            claims=[_claim()]))
        self.me = dict(seat=2, refs=["S1", "S2"], view="准备投3号", role="魔镜少女",
                       check="首夜验5号平民", side=[4], trust=[5], doubt=[3, 8],
                       change="首轮保3，次轮转疑", question="为什么改口？")

    def test_story_and_directions(self):
        story = [dict(kind="自述", detail="2号和3号均自称魔镜少女。", refs=["S1", "S3"]),
                 dict(kind="推测", detail="2号态度有变化。", refs=["S1", "S2"]),
                 dict(kind="实票", detail="2号投了4号。", refs=["V1E2-2"]),
                 dict(kind="疑似误听", detail="需核对8号的座号。", refs=["S2"])]
        rows = [dict(seat=5, trust=[2], refs=["S4"]),
                dict(seat=3, role="魔镜少女", doubt=[2], refs=["S3"]), self.me]
        live = _report(self.data, story=story, positions=rows,
                       gaps=[dict(seat=2, kind="意向", target=3, refs=["S2", "V1E2-2"])])["situation"]
        self.assertEqual([p["seat"] for p in live["positions"]], [2, 3, 5])
        self.assertEqual(live["positions"][0], self.me)
        self.assertEqual(len(live["story"]), 4)
        self.assertIn("2号投8号", live["story"][2]["detail"])
        self.assertIn("投3号", live["gaps"][0]["detail"])
        links = {row["kind"]: row["detail"] for row in live["links"]}
        self.assertEqual(links, {"单向质疑": "2号 → 8号", "相互对立": "2号 ↔ 3号",
                                 "互保": "2号 ↔ 5号", "身份对跳": "2号、3号均自称魔镜少女"})
        self.assertEqual(len(live["links"]), 4)
        self.data["board"]["roles"] = {}
        live = _report(self.data, positions=rows)["situation"]
        self.assertNotIn("身份对跳", str(live))

    def test_only_own_evidence(self):
        positions = [dict(seat=8, side=[4], refs=["V1E2-2"]), dict(seat=7, view="站4", refs=["V1E1-7"]),
                     dict(seat=5, role="女巫", refs=["C1"]), dict(seat=3, role="女巫", refs=["C1"]),
                     dict(seat=6, view="猜测", refs=["S4"]), dict(seat=2, refs=["S999"], side=[1]),
                     dict(seat=2, refs=["S2"], trust=[True], side=[13], doubt=[2], change="跨轮变化",
                          view="<script>"), None, [], dict(seat=2, refs=[{}])]
        story = [dict(kind=kind, detail="无效", refs=[ref]) for kind, ref in
                 (("自述", "V1E2-2"), ("实票", "S2"), ("疑似误听", "C1"), ("推测", "S99"))]
        live = _report(self.data, positions=positions, story=story)["situation"]
        self.assertFalse(any(live.values()))
        live = _report(self.data, positions=[self.me, self.me])["situation"]
        self.assertFalse(live["positions"])

    def test_invalid_extensions_preserve_old_rows(self):
        player = dict(seat=2, summary="先听", score=None, reason="", counter="", refs=["S1"])
        row = dict(players=[player], conflicts=[], relations=[])
        malformed = dict(row, story=None, positions="无效", gaps=[{}]*13)
        self.assertEqual(parse_result(json.dumps(malformed), self.data), row)

    def test_ballot_context(self):
        data = snapshot(_state(
            segments=[_speech(1, phase="election"), _speech(2, phase="day"),
                      _speech(3, phase=None), _speech(4, phase="day", day=2, text="昨天放逐我投3号"),
                      _speech(5, phase="day", day=2, text="上轮我投3号")],
            votes=[_vote(voter=2, target=8), _vote(voter=2, target=9, round=2),
                   _vote(voter=2, target=4, kind="sheriff_vote"), _vote(voter=7, target=8),
                   _vote(2, voter=2, target=8)]))
        for kind in ("意向", "自述已投"):
            for speech, ref in (("S1", "V1E1-2"), ("S2", "V1S1-2"), ("S2", "V1E2-2"),
                                ("S3", "V1E1-2"), ("S2", "V1E1-7"), ("S2", "V2E1-2")):
                gap = dict(seat=2, kind=kind, target=3, refs=[speech, ref])
                self.assertFalse(_report(data, gaps=[gap])["situation"]["gaps"])
        gap = dict(seat=2, kind="自述已投", target=3, refs=["S4", "V1E1-2"])
        self.assertTrue(_report(data, gaps=[gap])["situation"]["gaps"])
        for row in [dict(gap, kind="意向"), dict(gap, target=8), dict(gap, refs=["S4", "V2E1-2"]),
                    dict(gap, refs=["S5", "V2E1-2"]), dict(gap, refs=["S4", "V1S1-2"])]:
            self.assertFalse(_report(data, gaps=[row])["situation"]["gaps"])
