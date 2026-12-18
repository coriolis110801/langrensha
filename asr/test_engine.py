import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from asr.engine import MODEL_NAME, Engine

ROOT = Path(__file__).resolve().parents[1]
MODEL = Path(os.environ.get("NOTES_MODEL_DIR") or (ROOT / ".models" / MODEL_NAME))
SILENCE = base64.b64encode(bytes(640)).decode("ascii")


def read_pcm(name):
    with wave.open(str(MODEL / "test_wavs" / name)) as wf:
        if (
            wf.getnchannels() != 1
            or wf.getframerate() != 16000
            or wf.getsampwidth() != 2
        ):
            raise AssertionError(name)
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype="<i2").copy()


def frames_of(pcm, source, t0):
    if len(pcm) % 320:
        pcm = np.concatenate(
            [pcm, np.zeros(320 - (len(pcm) % 320), dtype=np.int16)]
        )
    out = []
    for index in range(0, len(pcm), 320):
        chunk = pcm[index : index + 320].astype("<i2").tobytes()
        out.append(
            {
                "source": source,
                "ts_ms": t0 + (index // 320) * 20,
                "pcm": base64.b64encode(chunk).decode("ascii"),
            }
        )
    return out


def silence(source, ts):
    return {"source": source, "ts_ms": ts, "pcm": SILENCE}


class EngineTest(unittest.TestCase):
    def require_model(self):
        if not MODEL.is_dir():
            if not os.environ.get("NOTES_MODEL_DIR"):
                self.skipTest("model missing")
            self.fail(f"NOTES_MODEL_DIR missing: {MODEL}")

    def assert_event(self, event, source):
        self.assertEqual(
            list(event), ["source", "start_ms", "end_ms", "text", "final"]
        )
        self.assertEqual(event["source"], source)
        self.assertIs(type(event["start_ms"]), int)
        self.assertIs(type(event["end_ms"]), int)
        self.assertIs(type(event["text"]), str)
        self.assertIs(type(event["final"]), bool)
        self.assertGreater(event["end_ms"], event["start_ms"])

    def test_init_rejects_bad_model_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrong = root / "other"
            wrong.mkdir()
            with self.assertRaises(ValueError):
                Engine(wrong)
            named = root / MODEL_NAME
            named.write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                Engine(named)
            named.unlink()
            named.mkdir()
            with self.assertRaises(ValueError):
                Engine(named)
            (named / "model.onnx").write_bytes(b"x")
            (named / "tokens.txt").write_text("a 0\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Engine(named)
            (named / "a.int8.onnx").write_bytes(b"x")
            (named / "b.int8.onnx").write_bytes(b"y")
            with self.assertRaises(ValueError):
                Engine(named)

    def test_bad_frames_do_not_move_clock(self):
        self.require_model()
        engine = Engine(MODEL)
        self.assertEqual(engine.flush(), [])
        engine.feed(silence("mic", 0))
        rejected = [
            {"source": "mic", "ts_ms": 20, "pcm": "!!!!"},
            {
                "source": "mic",
                "ts_ms": 20,
                "pcm": base64.b64encode(b"x" * 10).decode("ascii"),
            },
            {
                "source": "mic",
                "ts_ms": 20,
                "pcm": base64.b64encode(bytes(1280)).decode("ascii"),
            },
            {"source": "mic", "ts_ms": True, "pcm": SILENCE},
            {"source": "mic", "ts_ms": -1, "pcm": SILENCE},
            {"source": "mic", "ts_ms": 1.5, "pcm": SILENCE},
            {"source": "mic", "ts_ms": "20", "pcm": SILENCE},
            {"source": "nope", "ts_ms": 20, "pcm": SILENCE},
            {"source": "mic", "ts_ms": 20},
            {"source": "mic", "ts_ms": 20, "pcm": b"pcm"},
            ["mic", 20],
        ]
        for item in rejected:
            with self.assertRaises(ValueError):
                engine.feed(item)
        engine.feed(silence("mic", 20))
        with self.assertRaises(ValueError):
            engine.feed(silence("mic", 20))
        with self.assertRaises(ValueError):
            engine.feed(silence("mic", 10))
        engine.feed({"source": "game", "ts_ms": 0, "pcm": SILENCE, "extra": 1})
        with self.assertRaises(ValueError):
            engine.feed(silence("game", 0))
        engine.feed(silence("mic", 40))

    def test_dual_streams_flush_and_continue(self):
        self.require_model()
        engine = Engine(MODEL)
        mic = frames_of(read_pcm("0.wav"), "mic", 1_700_000_000_000)
        game = frames_of(read_pcm("1.wav"), "game", 1_800_000_000_000)
        seen = {"mic": [], "game": []}
        for index in range(max(len(mic), len(game))):
            if index < len(mic):
                for event in engine.feed(mic[index]):
                    self.assert_event(event, "mic")
                    self.assertFalse(event["final"])
                    self.assertNotIn("金融", event["text"])
                    seen["mic"].append(event)
            if index < len(game):
                for event in engine.feed(game[index]):
                    self.assert_event(event, "game")
                    self.assertFalse(event["final"])
                    self.assertNotIn("感兴趣", event["text"])
                    seen["game"].append(event)
        for source, frames in (("mic", mic), ("game", game)):
            texts = [event["text"] for event in seen[source]]
            self.assertTrue(texts)
            self.assertTrue(all(texts[i] != texts[i - 1] for i in range(1, len(texts))))
            self.assertTrue(all(event["start_ms"] == frames[0]["ts_ms"] for event in seen[source]))
        flushed = engine.flush()
        self.assertEqual([event["source"] for event in flushed], ["mic", "game"])
        mic_final, game_final = flushed
        self.assert_event(mic_final, "mic")
        self.assert_event(game_final, "game")
        self.assertTrue(mic_final["final"])
        self.assertTrue(game_final["final"])
        self.assertIn("感兴趣", mic_final["text"])
        self.assertNotIn("金融", mic_final["text"])
        self.assertTrue(game_final["text"].endswith("表现"), game_final["text"])
        self.assertNotIn("感兴趣", game_final["text"])
        self.assertEqual(mic_final["start_ms"], mic[0]["ts_ms"])
        self.assertEqual(mic_final["end_ms"], mic[-1]["ts_ms"] + 20)
        self.assertEqual(game_final["start_ms"], game[0]["ts_ms"])
        self.assertEqual(game_final["end_ms"], game[-1]["ts_ms"] + 20)
        with self.assertRaises(ValueError):
            engine.feed(mic[0])
        base = mic[-1]["ts_ms"] + 20
        again = []
        for index, frame in enumerate(mic):
            follow = dict(frame)
            follow["ts_ms"] = base + index * 20
            again.extend(engine.feed(follow))
        again.extend(engine.flush())
        finals = [event for event in again if event["final"]]
        self.assertEqual(len(finals), 1)
        self.assertEqual(finals[0]["source"], "mic")
        self.assertEqual(finals[0]["start_ms"], base)
        self.assertIn("感兴趣", finals[0]["text"])
        self.assertTrue(all(event["source"] == "mic" for event in again))
        self.assertTrue(all(event["start_ms"] == base for event in again))

    def test_silence_endpoint_then_new_segment(self):
        self.require_model()
        pcm = read_pcm("0.wav")
        engine = Engine(MODEL)
        t0 = 5_000_000_000_000
        early = []
        for frame in frames_of(pcm[: 320 * 100], "mic", t0):
            early.extend(engine.feed(frame))
        self.assertTrue(all(not event["final"] for event in early))
        ts = t0 + 2000
        final = None
        used = 0
        for index in range(150):
            events = engine.feed(silence("mic", ts))
            used = index + 1
            self.assertLessEqual(len(events), 1)
            if events and events[0]["final"]:
                final = events[0]
                break
            for event in events:
                self.assert_event(event, "mic")
                self.assertFalse(event["final"])
                self.assertEqual(event["start_ms"], t0)
            ts += 20
        self.assertIsNotNone(final)
        self.assertGreaterEqual(used, 40)
        self.assertLessEqual(used, 150)
        self.assert_event(final, "mic")
        self.assertTrue(final["final"])
        self.assertEqual(final["start_ms"], t0)
        self.assertEqual(final["end_ms"], ts + 20)
        self.assertIn("介绍", final["text"])
        self.assertNotIn("感兴趣", final["text"])
        with self.assertRaises(ValueError):
            engine.feed(silence("mic", ts))
        rest_t = ts + 20
        later = []
        for frame in frames_of(pcm[320 * 100 :], "mic", rest_t):
            later.extend(engine.feed(frame))
        later.extend(engine.flush())
        finals = [event for event in later if event["final"]]
        self.assertEqual(len(finals), 1)
        self.assert_event(finals[0], "mic")
        self.assertEqual(finals[0]["start_ms"], rest_t)
        self.assertIn("感兴趣", finals[0]["text"])
        self.assertTrue(all(event["start_ms"] == rest_t for event in later))

    def test_twenty_seconds_keeps_tail_without_padding_time(self):
        self.require_model()
        tail = read_pcm("1.wav")
        if len(tail) % 320:
            tail = np.concatenate(
                [tail, np.zeros(320 - (len(tail) % 320), dtype=np.int16)]
            )
        head = read_pcm("0.wav")
        need = 320_000 - len(tail)
        filler = np.tile(head, (need + len(head) - 1) // len(head))[:need]
        audio = np.concatenate([filler, tail])
        frames = frames_of(audio, "game", 0)
        self.assertEqual(len(frames), 1000)
        engine = Engine(MODEL)
        for frame in frames[:-1]:
            for event in engine.feed(frame):
                self.assert_event(event, "game")
                self.assertFalse(event["final"])
        last = engine.feed(frames[-1])
        self.assertEqual(len(last), 1)
        self.assert_event(last[0], "game")
        self.assertTrue(last[0]["final"])
        self.assertEqual(last[0]["start_ms"], 0)
        self.assertEqual(last[0]["end_ms"], 20_000)
        self.assertTrue(last[0]["text"].endswith("表现"), last[0]["text"][-40:])
        follow = frames_of(read_pcm("0.wav")[: 320 * 100], "game", 20_000)
        later = []
        for frame in follow:
            later.extend(engine.feed(frame))
        later.extend(engine.flush())
        finals = [event for event in later if event["final"]]
        self.assertEqual([event["source"] for event in finals], ["game"])
        self.assertEqual(finals[0]["start_ms"], 20_000)
        self.assertEqual(finals[0]["end_ms"], 20_000 + 100 * 20)

    def test_cli(self):
        self.require_model()
        frames = frames_of(read_pcm("1.wav"), "mic", 1_700_000_000_000)
        body = "".join(json.dumps(frame, ensure_ascii=False) + "\n" for frame in frames)
        done = self.run_cli(body, [str(MODEL)])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        events = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertTrue(any(not event["final"] for event in events))
        self.assertTrue(events[-1]["final"])
        self.assertTrue(events[-1]["text"].endswith("表现"), events[-1]["text"])
        self.assertEqual(events[-1]["source"], "mic")
        self.assertEqual(events[-1]["end_ms"], frames[-1]["ts_ms"] + 20)

        empty = self.run_cli("", [str(MODEL)])
        self.assertEqual(empty.returncode, 0, empty.stderr)
        self.assertEqual(empty.stdout, "")

        bad = self.run_cli(body.splitlines()[0] + "\n{]\n" + body.splitlines()[1] + "\n", [str(MODEL)])
        self.assertEqual(bad.returncode, 1)
        self.assertIn("坏行", bad.stderr)

        blank = self.run_cli("\n", [str(MODEL)])
        self.assertEqual(blank.returncode, 1)
        self.assertIn("坏行", blank.stderr)

        usage = self.run_cli("", [])
        self.assertEqual(usage.returncode, 1)
        self.assertIn("用法", usage.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            missing = self.run_cli("", [tmp])
        self.assertEqual(missing.returncode, 1)
        self.assertTrue(missing.stderr.strip())

    def run_cli(self, data, args):
        return subprocess.run(
            [sys.executable, "-m", "asr", *args],
            input=data,
            text=True,
            encoding="utf-8",
            capture_output=True,
            cwd=ROOT,
            check=False,
            timeout=90,
        )


if __name__ == "__main__":
    unittest.main()
