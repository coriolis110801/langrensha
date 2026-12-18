"""不启动 SSH、模型或设备。只在内存中模拟当前局与后台传输。"""

from io import BytesIO
import json
import os
import subprocess
import unittest
from unittest.mock import Mock, patch
import wave

from notes import asr_remote, capture, db, insights, review, service
from notes.speech import _TERMS

PCM = b"\x00\x02\x00\xfe" * 1600


class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.proc = self.enterContext(patch("notes.asr_remote.subprocess.Popen"))
        self.exchange = self.enterContext(patch("notes.asr_remote._exchange"))

    def test_fixed_command_wav_and_private_temporary_path(self):
        self.exchange.return_value = 0, json.dumps(dict(text=" 合成 ", duration=3.5)).encode()
        self.assertEqual(asr_remote.transcribe(PCM), "合成")
        argv = self.proc.call_args.args[0]
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertIn("BatchMode=yes", argv)
        self.assertEqual(argv[-2], "mac-mini")
        self.assertFalse(self.proc.call_args.kwargs["shell"])
        self.assertEqual(self.proc.call_args.kwargs["stderr"], subprocess.DEVNULL)
        for token in ("TemporaryDirectory", "os.umask(0o077)", "minimax-asr", "timeout=25"):
            self.assertIn(token, asr_remote._REMOTE)
        data = self.exchange.call_args.args[1]
        with wave.open(BytesIO(data)) as wav:
            self.assertEqual((wav.getframerate(), wav.getsampwidth(), wav.getnchannels()), (16000, 2, 1))
            self.assertEqual(wav.readframes(wav.getnframes()), PCM)

    def test_no_outbound_on_silence_invalid_input_or_revoke(self):
        for data in (b"", bytes(32000), b"a"*3199, PCM*101, PCM+b"x"):
            self.assertEqual(asr_remote.transcribe(data), "")
        self.assertEqual(asr_remote.transcribe(PCM, permitted=lambda: False), "")
        self.proc.assert_not_called()
        self.assertEqual(asr_remote.transcribe(PCM, permitted=Mock(side_effect=[True, False])), "")
        self.exchange.assert_not_called()

    def test_malformed_and_timeout(self):
        for result in (b'private detail', b'{"text":"x"}', b'{"text":"x","duration":-1}',
                       b'{"text":"x","duration":true}', b'{"text":"x","duration":NaN}',
                       b'{"text":"x","duration":1e309}', b'{"text":"x","text":"y","duration":3}'):
            self.exchange.return_value = 0, result
            self.assertEqual(asr_remote.transcribe(PCM), "")
        self.exchange.side_effect = TimeoutError("private")
        self.assertEqual(asr_remote.transcribe(PCM), "")
        self.proc.return_value.__enter__.return_value.kill.assert_called_once()


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NOTES_DB=":memory:"))
        db.reset()
        self.addCleanup(db.reset)
        self.enterContext(patch.object(capture, "_session", None))
        self.enterContext(patch.object(review, "_scope", None))
        self.enterContext(patch.object(capture, "begin", side_effect=capture.Session))
        self.enterContext(patch.object(capture, "release_game"))
        self.enterContext(patch.object(capture, "wait_flush", return_value=True))
        self.enterContext(patch("notes.review.threading.Thread"))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError))
        self.send = self.enterContext(patch.object(asr_remote, "transcribe", return_value="七号是平民。"))
        self.clock = self.enterContext(patch.object(review, "monotonic", return_value=0))
        self.rid = 0

    def act(self, op, **fields):
        self.rid += 1
        if op != "new_game":
            fields["game_id"] = self.gid
        status, data = service.handle(dict(op=op, request_id=str(self.rid), **fields))
        self.assertEqual(status, 200, data)
        return json.loads(data)

    def new(self, consent=True):
        data = self.act("new_game", my_seat=4, **({"review_audio": True} if consent else {}))
        self.gid = data["game_id"]
        self.token = data.get("review_token")
        self.act("select", seat=7)

    def start(self):
        self.act("start", consent=True, review_token=self.token, review_audio=True)
        return review._scope

    def state(self, token=None):
        return json.loads(service.state(self.gid, token))

    @staticmethod
    def publish(source="game", text="七号是平民", pcm=PCM):
        capture.publish(capture.current(), [dict(source=source, text=text, final=True, review_pcm=pcm)])

    def test_no_legacy_manual_or_cross_game_grant(self):
        self.new(False)
        self.assertIsNone(self.token)
        self.assertIsNone(self.start())
        self.publish()
        self.act("stop")
        self.new()
        previous = self.token
        self.new()
        self.act("start", consent=True, review_token=previous, review_audio=True)
        self.publish()
        self.assertIsNone(review._scope)
        self.act("stop")
        self.new()
        self.act("start", consent=True)
        self.publish()
        self.assertIsNone(review._scope)
        self.send.assert_not_called()

    def test_waiting_renewal_and_old_page_expiry(self):
        self.new()
        for t in range(10, 241, 10):
            self.clock.return_value = t
            self.assertEqual(self.state(self.token)["game"]["review"]["status"], "waiting")
        scope = self.start()
        self.publish()
        self.clock.return_value = 250
        self.state()
        self.clock.return_value = 256
        self.assertNotIn("review", self.state(self.token)["game"])
        scope.run()
        self.send.assert_not_called()

    def test_channels_and_m4_only_when_finished(self):
        self.new()
        scope = self.start()
        self.publish("mic", "串音")
        self.publish(pcm=bytes(3200))
        self.publish()
        self.assertEqual(len(scope.queue), 1)
        self.assertNotIn("review_pcm", str(self.state()))
        self.assertNotIn(self.token, str(self.state()))
        self.act("select", seat=4)
        self.publish("game", "本人的游戏回声")
        self.publish("mic", "我的发言")
        service._select(self.gid, None)
        self.publish("mic", "未确认")
        self.act("select", seat=9)
        self.assertEqual([job.source for job in scope.queue], ["game", "mic"])
        self.assertTrue(insights._Input(self.gid).empty)
        self.send.side_effect = ["七号是平民。", "我的发言。"]
        scope.run()
        self.assertEqual(self.send.call_count, 2)
        self.assertFalse(review.pending(self.gid))
        game = self.state()["segments"][0]
        self.assertEqual(game["text"], "七号是平民\n七号是平民。")
        self.assertTrue(game["originals"][1]["review"]["accepted"])
        data = insights._Input(self.gid).data
        self.assertNotIn("originals", str(data))
        self.assertNotIn("review_pcm", str(data))
        self.assertIn("七号是平民。", str(data))
        self.assertEqual([s["seat"] for s in data["speeches"]], [7, 4])
        self.assertIn("我的发言。", str(data))
        self.act("review_off")
        self.assertEqual(insights._Input(self.gid).data, data)
        for local in ("本人的游戏回声", "未确认"):
            self.assertIn(local, str(self.state()["segments"]))
            self.assertNotIn(local, str(data))

    def test_manual_game_keeps_previous_channels(self):
        self.new(False)
        self.act("start", consent=True)
        self.act("select", seat=4)
        self.publish("game", "旧游戏路")
        self.publish("mic", "旧麦路")
        service._select(self.gid, None)
        self.publish("mic", "手动局麦路")
        self.act("pause")
        self.assertCountEqual([s["text"] for s in insights._Input(self.gid).data["speeches"]],
                              ["旧游戏路", "旧麦路", "手动局麦路"])
        self.send.assert_not_called()

    def test_reverse_order_mismatch_and_manual_edit(self):
        self.new()
        scope = self.start()
        self.publish()
        self.publish(text="不是三号")
        self.act("select", seat=8)
        scope.queue.reverse()
        self.send.side_effect = ["是三号", "七号是平民。"]
        scope.run()
        segment = self.state()["segments"][0]
        self.assertEqual(segment["text"], "七号是平民。\n不是三号")
        self.assertFalse(segment["originals"][1]["review"]["accepted"])
        self.publish(text="八号发言")
        self.act("select", seat=6)
        job = scope.queue[0]
        def edit(*args, **kwargs):
            self.act("edit", segment_id=job.segment, text="人工核对")
            return "八号发言。"
        self.send.side_effect = edit
        scope.run()
        self.assertEqual(db.get_segment(db.connect(), job.segment)["text"], "人工核对")
        self.assertNotIn("八号发言。", str(self.state()))

    def test_stop_discards_queued_and_late_results(self):
        self.new()
        scope = self.start()
        for _ in range(6):
            self.publish()
        self.assertEqual(len(scope.queue), 4)
        def stop(pcm, *, permitted):
            self.act("review_off")
            return "七号是平民。"
        self.send.side_effect = stop
        scope.run()
        self.assertEqual(self.send.call_count, 1)
        self.assertIsNone(review._scope)
        self.assertNotIn("七号是平民。", str(self.state()))
        self.assertFalse(scope.queue or scope.pending)

    def test_timeout_pause_and_resume(self):
        self.new()
        scope = self.start()
        self.publish()
        self.send.side_effect = TimeoutError
        scope.run()
        self.assertFalse(scope.pending)
        self.assertEqual(self.state()["segments"][0]["text"], "七号是平民")
        self.publish()
        self.act("pause")
        self.act("resume", consent=True, review_token=self.token, review_audio=True)
        self.publish()
        scope.run()
        self.assertIsNone(review._scope)
        self.assertEqual(self.send.call_count, 1)

    def test_protected_words_numbers_and_negations(self):
        prefix = "我刚才听到了七号说自己是"
        for word in _TERMS:
            self.assertFalse(review._accept(prefix + word, prefix + "好人"), word)
        self.assertFalse(review._accept(prefix, prefix.replace("七", "八")))
        self.assertFalse(review._accept(prefix, prefix.replace("是", "不是")))
        self.assertFalse(review._accept("七号不是狼八号是狼", "七号是狼八号不是狼"))
        self.assertTrue(review._accept(prefix, prefix + "。"))
