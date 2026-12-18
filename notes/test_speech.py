"""模拟双路文字与换人。只使用内存库和模拟引擎。"""

import json
import os
import queue
import threading
import unittest
from unittest.mock import Mock, patch

from notes import capture, db, evidence, service


def event(source, text, final=True):
    return dict(source=source, text=text, final=final)


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.enterContext(patch.object(capture, "_session", None))
        self.enterContext(patch.object(capture, "begin", side_effect=capture.Session))
        self.enterContext(patch.object(capture, "release_game"))
        self.enterContext(patch.object(capture, "wait_flush", side_effect=self.flush))
        self.rid = 0
        self.gid = self.action("new_game", my_seat=4)["game_id"]
        self.action("select", seat=7)

    @staticmethod
    def flush(session, timeout):
        done = threading.Event()
        session.commands.put(("flush", done))
        capture._service_commands(session)
        return done.is_set()

    def action(self, op, **kwargs):
        self.rid += 1
        if op != "new_game":
            kwargs["game_id"] = self.gid
        status, data = service.handle(dict(op=op, request_id=str(self.rid), **kwargs))
        self.assertEqual(status, 200, data)
        return json.loads(data)

    def state(self):
        return json.loads(service.state(self.gid))

    def test_corrections_for_both_channels_and_suppression(self):
        self.action("start", consent=True)
        session = capture.current()
        self.assertFalse(capture._allow(session, "mic"))
        self.assertTrue(capture._allow(session, "game"))
        for final in (False, True):
            capture.publish(session, [event("mic", "串音", final), event("game", "一张大龙牌", final)])
            self.assertEqual(self.state()["interim"], {"game": "" if final else "一张大狼牌", "mic": ""})
        self.action("select", seat=4)
        self.assertTrue(capture._allow(session, "mic"))
        self.assertTrue(capture._allow(session, "game"))
        for final in (False, True):
            capture.publish(session, [event("mic", "预言家的演员结果", final)])
            self.assertEqual(self.state()["interim"]["mic"], "" if final else "预言家的验人结果")
        service._select(self.gid, None)
        self.assertTrue(capture._allow(session, "mic"))
        self.assertFalse(capture._allow(session, "game"))
        capture.publish(session, [event("mic", "昨晚的艳人结果"), event("game", "漏音")])
        self.action("pause")
        rows = evidence.snapshot(self.state())["speeches"]
        self.assertEqual([(r["seat"], r["text"]) for r in rows], [
            (7, "一张大狼牌"), (4, "预言家的验人结果"), (4, "昨晚的验人结果")])

    def test_queue_and_tail_stay_with_old_speaker(self):
        self.action("start", consent=True)
        session = capture.current()
        session.engine = Mock()
        session.engine.flush.side_effect = [[event("mic", "串音"), event("game", "七号尾音")], []]
        session.engine.feed.side_effect = lambda frame: [event(frame["source"], "四号发言")]
        session.io_q = queue.Queue()
        session.proc = Mock()
        session.proc.poll.return_value = 0

        def lines():
            yield b'{"source":"mic","ts_ms":0}'
            yield b'{"source":"game","ts_ms":0}'
            self.action("select", seat=4)
            yield b'{"source":"mic","ts_ms":20}'  # 跨换座的读取
            yield b'{"source":"mic","ts_ms":40}'
            yield b''

        session.proc.stdout.readline.side_effect = lines()
        capture._read_stdout(session)
        capture._live_loop(session)
        session.engine.feed.assert_called_once_with(dict(source="mic", ts_ms=40))
        rows = evidence.snapshot(self.state())["speeches"]
        self.assertEqual([(r["seat"], r["text"]) for r in rows], [(7, "七号尾音"), (4, "四号发言")])

    def test_failed_flush_pauses_instead_of_reusing_the_old_stream(self):
        self.action("start", consent=True)
        session = capture.current()
        session.hold = True
        session.engine = Mock()
        session.engine.flush.side_effect = RuntimeError("模拟清流失败")
        session.commands.put(("flush", threading.Event()))
        with patch.object(capture, "_prepare"):
            capture._thread_main(session)
        self.assertTrue(session.done.is_set())
        self.assertIsNone(capture.current())
        self.assertEqual(self.state()["game"]["status"], "paused")
        self.assertEqual(self.state()["error"], db.CRASH_ERROR)

    def test_demo_old_text_and_edits_stay_verbatim(self):
        self.action("start_demo", consent=True)
        session = capture.current()
        self.assertTrue(capture._allow(session, "mic"))
        capture.publish(session, [event("mic", "大龙牌"), event("game", "预言家的演员结果")])
        self.action("stop")
        game, mic = self.state()["segments"]
        self.assertEqual((game["text"], mic["text"]), ("预言家的演员结果", "大龙牌"))
        self.action("edit", segment_id=game["id"], text="昨晚的艳人结果")
        old = self.state()["segments"]
        self.assertEqual(old[0]["text"], "昨晚的艳人结果")
        self.action("new_game", my_seat=1)
        self.assertEqual(self.state()["segments"], old)

    def test_ordinary_words_unchanged(self):
        for text in ("别人", "预言家验别人", "昨晚的演员表现很好", "演员结果", "预言家的演员",
                     "昨晚的别人结果", "大龙", "大狼牌", "昨夜验人结果"):
            self.assertEqual(capture._correct_speech(text), text)

    def test_originals_are_local_only_and_survive_edit(self):
        from notes import insights
        self.action("start", consent=True)
        session = capture.current()
        self.assertEqual(self.state()["game"]["asr"], "sherpa")
        self.assertIsNone(db.connect().execute("SELECT 1 FROM sqlite_master WHERE name='asr_originals'").fetchone())
        capture.publish(session, [
            dict(event("game", "二号发的不是查沙"), asr="paraformer"),
            dict(event("game", "大龙牌"), asr="fallback"),
            dict(event("mic", "别人的串音"), asr="paraformer"),
        ])
        self.assertEqual(self.state()["game"]["asr"], "fallback")
        self.action("pause")
        game, = self.state()["segments"]
        self.assertEqual(game["text"], "二号发的不是查杀\n大狼牌")
        self.assertEqual(game["originals"], [dict(asr="paraformer", text="二号发的不是查沙"),
                                            dict(asr="fallback", text="大龙牌")])
        for snapshot in (service.export_text(self.gid), insights._read(self.gid), insights._Input(self.gid).data):
            self.assertNotIn("查沙", str(snapshot))
            self.assertNotIn("串音", str(snapshot))
            self.assertNotIn("originals", str(snapshot))
            self.assertIn("查杀", str(snapshot))
        self.action("edit", segment_id=game["id"], text="我没说大龙牌")
        edited, = self.state()["segments"]
        self.assertEqual(edited["text"], "我没说大龙牌")
        self.assertEqual(edited["originals"], game["originals"])
        self.assertIn("我没说大龙牌", str(insights._Input(self.gid).data))

    def test_gaming_terms_keep_negation_and_seat_numbers(self):
        examples = [
            ("二号给四号发的是金水不是查沙", "二号给四号发的是金水不是查杀"),
            ("五号是我昨晚救的饮水六号才是我的金水", "五号是我昨晚救的银水六号才是我的金水"),
            ("一号不是奇迹伤人二号不是觉醒隐狼今天我投三号", "一号不是奇迹商人二号不是觉醒隐狼今天我投三号"),
        ]
        for heard, wanted in examples:
            self.assertEqual(capture._correct_speech(heard), wanted)
        for heard, wanted in [
            ("镜子棉", "镜子面"), ("贫民", "平民"), ("艳人结果", "验人结果"),
            ("金睡", "金水"), ("汗跳", "悍跳"), ("倒勾", "倒钩"), ("警灰流", "警徽流"),
            ("推水了", "退水了"), ("狼吭", "狼坑"), ("魔境少女", "魔镜少女"),
            ("觉醒银狼", "觉醒隐狼"), ("大龙牌", "大狼牌"),
        ]:
            with self.subTest(heard=heard):
                self.assertEqual(capture._correct_speech("12号不是" + heard), "12号不是" + wanted)
        for text in ("饮水机坏了", "七号别忘了饮水", "大龙不在", "这场奇迹伤人不浅",
                     "别人不想查沙子", "今天没有演员", "不是我把警徽留给3号"):
            self.assertEqual(capture._correct_speech(text), text)

    @patch("asr.para.Paraformer")
    @patch("asr.engine.Engine")
    def test_optional_local_model_load(self, primary, refiner):
        demo = capture.Session(self.gid, "demo")
        capture._load_engine(demo, "mock")
        refiner.assert_not_called()
        session = capture.Session(self.gid, "live")
        refiner.side_effect = ImportError("missing")
        capture._load_engine(session, "mock")
        self.assertIs(session.engine, primary.return_value)
        self.assertEqual(session.asr, "sherpa")
        refiner.side_effect = None
        capture._load_engine(session, "mock")
        self.assertEqual(session.asr, "ready")
        self.assertIs(session.engine.refiner, refiner.return_value)
