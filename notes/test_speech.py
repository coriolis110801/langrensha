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
