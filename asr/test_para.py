"""合成帧、模拟模型，检查复听边界及失败回退。"""

import base64
import unittest
from unittest.mock import Mock

import numpy as np

from asr.engine import Engine, FRAME_SAMPLES, SEGMENT_SAMPLES, SOURCES, _Lane
from asr.para import Paraformer


def frame(source, ts, value=1000):
    data = np.full(FRAME_SAMPLES, value, dtype="<i2")
    return dict(source=source, ts_ms=ts, pcm=base64.b64encode(data).decode())


class ParaTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine.__new__(Engine)
        self.rec = self.engine._rec = Mock()
        self.rec.is_ready.return_value = self.rec.is_endpoint.return_value = False
        self.rec.get_result.return_value = "初稿"
        self.engine._lanes = {source: _Lane(Mock()) for source in SOURCES}
        self.refine = self.engine.refiner = Mock(return_value="复听")

    def test_endpoint_and_flush_are_isolated(self):
        e = self.engine
        self.assertEqual(e.feed(frame("mic", 20))[0]["text"], "初稿")
        e.feed(frame("game", 10, -1000))
        self.refine.assert_not_called()
        self.rec.is_endpoint.return_value = True
        item, = e.feed(frame("mic", 40))
        self.assertEqual(item, dict(source="mic", start_ms=20, end_ms=60, text="复听",
                                    final=True, asr="paraformer"))
        self.assertEqual(e._lanes["mic"].pcm, [])
        np.testing.assert_array_equal(self.refine.call_args.args[0], np.full(640, 1000 / 32768))
        item, = e.flush()
        self.assertEqual((item["source"], item["end_ms"]), ("game", 30))
        np.testing.assert_array_equal(self.refine.call_args.args[0], np.full(320, -1000 / 32768))
        self.assertEqual(e._lanes["game"].pcm, [])
        self.assertEqual(e.flush(), [])

    def test_review_receives_only_real_frames_while_authorized(self):
        engine = self.engine
        engine.review_audio = True
        pair = [frame("game", 0, -1000), frame("game", 20, 500)]
        for item in pair:
            self.assertNotIn("review_pcm", str(engine.feed(item)))
        event, = engine.flush()
        self.assertEqual(event["review_pcm"], b"".join(base64.b64decode(item["pcm"]) for item in pair))
        engine.feed(frame("game", 40))
        engine.review_audio = False
        self.assertNotIn("review_pcm", engine.flush()[0])
        self.assertEqual(engine._lanes["game"].pcm, [])

    def test_maximum_duration_and_empty_output(self):
        self.refine.return_value = ""
        for i in range(SEGMENT_SAMPLES // FRAME_SAMPLES):
            events = self.engine.feed(frame("game", 20 * i))
        self.assertEqual(self.refine.call_args.args[0].size, SEGMENT_SAMPLES)
        self.assertEqual((events[0]["text"], events[0]["asr"]), ("初稿", "fallback"))
        self.assertEqual(self.engine._lanes["game"].pcm, [])

    def test_error_and_silence(self):
        e = self.engine
        self.refine.side_effect = RuntimeError("模拟错误")
        e.feed(frame("mic", 0))
        self.assertEqual(e.flush()[0]["asr"], "fallback")
        self.assertEqual(e._lanes["mic"].pcm, [])
        self.rec.get_result.return_value = ""
        e.feed(frame("game", 0, 0))
        self.assertEqual(e.flush(), [])
        self.refine.assert_called_once()
        for samples in (np.zeros(32000), np.ones(32000), np.ones(320)):
            self.assertEqual(Paraformer.__new__(Paraformer)(samples), "")

    def test_unconfigured_stream_is_unchanged(self):
        self.engine.refiner = None
        self.engine.feed(frame("game", 0))
        self.assertEqual(self.engine._lanes["game"].pcm, [])
        self.assertEqual(self.engine.flush(), [dict(source="game", start_ms=0, end_ms=20,
                                                   text="初稿", final=True)])

    def test_lfr_cmvn_and_biased_token_length(self):
        m = Paraformer.__new__(Paraformer)
        m._knf = Mock()
        m._opts = Mock()
        bank = m._knf.OnlineFbank.return_value
        bank.num_frames_ready = 8
        bank.get_frame.side_effect = lambda i: np.full(80, i, dtype=np.float32)
        m._shift, m._scale = 1, 2
        m._tokens = ["<blank>", "<s>", "</s>", "查", "杀", "错"]
        m._model = Mock()
        logits = np.eye(6)[[0, 3, 2, 4, 5]][None]
        m._model.run.return_value = logits, np.array([3])
        self.assertEqual(m(np.linspace(-.1, .1, 3200)), "查杀")
        feeds = m._model.run.call_args.args[1]
        self.assertEqual(feeds["speech"].shape, (1, 2, 560))
        self.assertEqual(feeds["speech"].dtype, np.float32)
        self.assertEqual(feeds["speech_lengths"].dtype, np.int32)
        np.testing.assert_array_equal(feeds["speech"][0, :, ::80],
                                      [[2, 2, 2, 2, 4, 6, 8], [8, 10, 12, 14, 16, 16, 16]])
