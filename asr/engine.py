"""共享一个 Zipformer2 CTC 识别器，mic 与 game 各持有独立 stream。"""

import base64
import binascii
from pathlib import Path

import numpy as np
import sherpa_onnx

MODEL_NAME = "sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01"
SAMPLE_RATE = 16000
FRAME_BYTES = 640
FRAME_SAMPLES = FRAME_BYTES // 2
FRAME_MS = 20
SEGMENT_SAMPLES = 20 * SAMPLE_RATE
# 尾静音只用来把 CTC 末字解完，不计入样本数和时间戳。
TAIL_SAMPLES = SAMPLE_RATE * 66 // 100
SOURCES = ("mic", "game")


class _Lane:
    def __init__(self, stream):
        self.stream = stream
        self.last_ts = None
        self.origin = None
        self.last_frame_ts = None
        self.samples = 0
        self.emitted = ""
        self.pcm = []


class Engine:
    """调用方单线程使用。可选本机复听只暂存当前段，不写入文件。"""

    review_audio = False

    def __init__(self, model_dir, *, refiner=None):
        self.refiner = refiner
        path = Path(model_dir)
        if path.name != MODEL_NAME:
            raise ValueError(f"model_dir 必须名为 {MODEL_NAME}")
        if not path.is_dir():
            raise ValueError("model_dir 不是目录")
        tokens = path / "tokens.txt"
        if not tokens.is_file():
            raise ValueError("缺少 tokens.txt")
        models = [
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix == ".onnx" and "int8" in item.name
        ]
        if len(models) != 1:
            raise ValueError("需要恰好一个 int8 onnx")
        self._rec = sherpa_onnx.OnlineRecognizer.from_zipformer2_ctc(
            tokens=str(tokens),
            model=str(models[0]),
            num_threads=2,
            sample_rate=SAMPLE_RATE,
            feature_dim=80,
            enable_endpoint_detection=True,
            decoding_method="greedy_search",
            provider="cpu",
        )
        self._lanes = {name: _Lane(self._rec.create_stream()) for name in SOURCES}

    def feed(self, frame):
        source, ts, samples = _parse(frame)
        lane = self._lanes[source]
        if lane.last_ts is not None and ts <= lane.last_ts:
            raise ValueError("ts_ms 必须严格大于该路上一次")
        lane.last_ts = ts
        if lane.origin is None:
            lane.origin = ts
        lane.last_frame_ts = ts
        lane.samples += FRAME_SAMPLES
        if self.refiner is not None or self.review_audio:
            lane.pcm.append(samples)
        lane.stream.accept_waveform(SAMPLE_RATE, samples)
        _drain(self._rec, lane)
        if lane.samples >= SEGMENT_SAMPLES:
            return self._settle(source, lane, tail=True)
        if self._rec.is_endpoint(lane.stream):
            return self._settle(source, lane, tail=False)
        text = self._rec.get_result(lane.stream)
        if text and text != lane.emitted:
            lane.emitted = text
            return [_event(source, lane, text, False)]
        return []

    def flush(self):
        events = []
        for source in SOURCES:
            lane = self._lanes[source]
            if lane.samples > 0:
                events.extend(self._settle(source, lane, tail=True))
            else:
                self._rec.reset(lane.stream)
        return events

    def _settle(self, source, lane, *, tail):
        if tail:
            lane.stream.accept_waveform(
                SAMPLE_RATE, np.zeros(TAIL_SAMPLES, dtype=np.float32)
            )
            lane.stream.input_finished()
        _drain(self._rec, lane)
        text = self._rec.get_result(lane.stream)
        # 不复听流式识别判空的段，避免静音幻觉。CTC 补尾的零不进入复听。
        backend = "fallback"
        samples = None
        try:
            if lane.pcm and text.strip():
                samples = np.concatenate(lane.pcm)
            if self.refiner is not None and samples is not None:
                refined = self.refiner(samples)
                if isinstance(refined, str) and refined.strip():
                    text, backend = refined.strip(), "paraformer"
        except Exception:
            pass  # 复听失败，仍发布本段已有的 Sherpa 终稿。
        finally:
            lane.pcm.clear()
        events = [_event(source, lane, text, True)] if text else []
        if self.refiner is not None and events:
            events[0]["asr"] = backend
        if self.review_audio and samples is not None and events:
            events[0]["review_pcm"] = (samples * 32768).astype("<i2").tobytes()
        if tail:
            lane.stream = self._rec.create_stream()
        else:
            self._rec.reset(lane.stream)
        lane.origin = None
        lane.last_frame_ts = None
        lane.samples = 0
        lane.emitted = ""
        return events


def _drain(recognizer, lane):
    while recognizer.is_ready(lane.stream):
        recognizer.decode_stream(lane.stream)


def _event(source, lane, text, final):
    return {
        "source": source,
        "start_ms": lane.origin,
        "end_ms": lane.last_frame_ts + FRAME_MS,
        "text": text,
        "final": final,
    }


def _parse(frame):
    if not isinstance(frame, dict):
        raise ValueError("帧必须是对象")
    source = frame.get("source")
    ts = frame.get("ts_ms")
    pcm = frame.get("pcm")
    if source not in SOURCES:
        raise ValueError("source 必须是 mic 或 game")
    if type(ts) is not int or ts < 0:
        raise ValueError("ts_ms 必须是非负整数")
    if not isinstance(pcm, str):
        raise ValueError("pcm 必须是 640 字节 s16le 的 base64")
    try:
        raw = base64.b64decode(pcm, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("pcm 必须是 640 字节 s16le 的 base64")
    if len(raw) != FRAME_BYTES:
        raise ValueError("pcm 必须是 640 字节 s16le 的 base64")
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32)
    samples /= np.float32(32768)
    return source, ts, samples
