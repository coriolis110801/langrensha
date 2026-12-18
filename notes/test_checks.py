"""查验同音词和后台复核。只有内存库和虚构的转写、音频及模型响应。"""

import json
import os
import unittest
from unittest.mock import patch

from notes import asr_remote, capture, db, insights, minimax, review, service
from notes.speech import correct_speech


class CheckTests(unittest.TestCase):
    def test_all_seats_and_verbatim_correct_checks(self):
        for seat, word in enumerate([*"一二三四五六七八九十", "十一", "十二"], 1):
            with self.subTest(seat=seat):
                expected = f"昨晚验{seat}号是平民"
                for heard in (f"昨晚燕{word}号是平民", f"昨晚言{seat}号是平民"):
                    self.assertEqual(correct_speech(heard), expected)
                for text in (expected, f"验{word}", f"验{word}号是平民", f"验{word}是查杀"):
                    self.assertEqual(correct_speech(text), text)

    def test_user_examples_and_negative_results(self):
        for heard, expected in (
            ("燕思是个平民啊", "验4是个平民啊"),
            ("燕斯是个平民", "验4是个平民"),
            ("你说嗨燕思是个平民啊", "你说嗨验4是个平民啊"),
            ("我验思号不是平民，是女巫", "我验4号不是平民，是女巫"),
            ("首夜艳十一金水，昨晚燕十二号是查杀", "首夜验11金水，昨晚验12号是查杀"),
            ("5号说他没燕四号是狼，12号也不信", "5号说他没验4号是狼，12号也不信"),
            ("我昨夜演了四号是个猎人，不是守卫", "我昨夜验了4号是个猎人，不是守卫"),
            ("昨晚雁 １１ 号是狼人，今天投3号", "昨晚验 １１ 号是狼人，今天投3号"),
        ):
            with self.subTest(heard=heard):
                self.assertEqual(correct_speech(heard), expected)
                self.assertEqual(correct_speech(expected), expected)

    def test_ambiguous_phrases_names_and_neighbouring_numbers(self):
        for text in (
            "发言四号是个平民", "遗言十一号是狼人", "预言家说四号是平民", "预言四号是金水",
            "表演四号是个平民", "他在演戏", "我演一个平民", "我演了三个狼人",
            "我叫燕思是个平民", "燕思是个平民百姓", "燕斯今天说四号是个平民",
            "燕思是个好名字", "燕思", "燕四号", "昨晚燕十一", "四号是个平民",
            "燕十三号是个平民", "燕一二号是狼", "燕零号是狼人", "燕14号是平民",
            "燕４５号是平民", "燕思5号是狼人", "2燕思是个平民", "燕思，5号是平民",
            "昨晚没验4，11号不是平民", "燕四不是说十二号是查杀", "燕四号是狼人杀玩家",
        ):
            with self.subTest(text=text):
                self.assertEqual(correct_speech(text), text)

    def test_local_cloud_originals_and_m4_request(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.enterContext(patch.object(capture, "_session", None))
        self.enterContext(patch.object(review, "_scope", None))
        self.enterContext(patch.object(capture, "begin", side_effect=capture.Session))
        self.enterContext(patch.object(capture, "release_game"))
        self.enterContext(patch.object(capture, "wait_flush", return_value=True))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError))
        worker = self.enterContext(patch("threading.Thread"))
        self.enterContext(patch.object(asr_remote, "transcribe", side_effect=[
            "燕斯是个平民", "燕十一号是女巫", "燕四号是金水"]))
        infer = self.enterContext(patch.object(minimax, "infer", return_value='{"players":[],"conflicts":[],"relations":[]}'))

        def action(op, **args):
            status, body = service.handle(dict(op=op, request_id=op+str(args.get("seat", "")), **args))
            self.assertEqual(status, 200, body)
            return json.loads(body)

        created = action("new_game", my_seat=2, review_audio=True)
        gid = created["game_id"]
        action("select", game_id=gid, seat=7)
        action("start", game_id=gid, review_audio=True, consent=True, review_token=created["review_token"])
        local = "燕思是个平民啊"
        capture.publish(capture.current(), [dict(source="game", text=local, final=False)])
        self.assertEqual(json.loads(service.state(gid))["interim"]["game"], "验4是个平民啊")
        for text in (local, "燕十二号是女巫", "燕四号不是金水"):
            capture.publish(capture.current(), [dict(source="game", text=text, final=True,
                            asr="paraformer", review_pcm=b"\x00\x02\x00\xfe" * 1600)])
        action("select", game_id=gid, seat=8)
        self.assertTrue(insights._Input(gid).empty)
        review._scope.run()
        row = json.loads(service.state(gid))["segments"][0]
        expected = "验4是个平民\n验12号是女巫\n验4号不是金水"
        self.assertEqual(row["text"], expected)
        self.assertEqual(row["originals"][0], dict(asr="paraformer", text=local,
                         review=dict(accepted=True, text="燕斯是个平民")))
        self.assertEqual([o["review"]["accepted"] for o in row["originals"]], [True, False, False])

        manager = insights.Insights()
        token = manager.handle(dict(op="enable", consent=True, game_id=gid))["token"]
        manager.handle(dict(op="poll", game_id=gid, token=token))
        job = worker.call_args.kwargs
        job["target"](*job["args"])
        infer.assert_called_once()
        prompt = infer.call_args.args[0]
        speech, = json.loads(prompt.splitlines()[-2])["snapshot"]["speeches"]
        self.assertEqual((speech["seat"], speech["text"]), (7, expected))
        for raw in ("燕思", "燕斯", "originals"):
            self.assertNotIn(raw, prompt)

        action("edit", game_id=gid, segment_id=row["id"], text=local)
        action("stop", game_id=gid)
        self.assertEqual(json.loads(service.state(gid))["segments"][0]["text"], local)
