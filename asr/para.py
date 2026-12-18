"""本地 FunASR 中文 Paraformer-large 量化模型。只接受内存中的单声道样本。"""

import json
import re

import numpy as np


class Paraformer:
    def __init__(self, path):
        import kaldi_native_fbank as knf
        import onnxruntime as ort

        self._knf = knf
        self._opts = knf.FbankOptions()
        frame = self._opts.frame_opts
        frame.samp_freq = 16000
        frame.window_type = "hamming"
        frame.frame_length_ms = 25
        frame.frame_shift_ms = 10
        frame.snip_edges = True
        frame.dither = 1.0
        self._opts.mel_opts.num_bins = 80
        self._opts.energy_floor = 0
        self._tokens = json.loads((path / "tokens.json").read_text(encoding="utf-8"))
        mvn = (path / "am.mvn").read_text(encoding="utf-8")
        shift, scale = re.findall(r"<LearnRateCoef>\s+0\s+\[([^\]]+)\]", mvn)
        self._shift, self._scale = (np.fromstring(v, dtype=np.float32, sep=" ") for v in (shift, scale))
        if any(v.size != 560 or not np.isfinite(v).all() for v in (self._shift, self._scale)):
            raise ValueError("Paraformer 归一化参数不匹配")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._model = ort.InferenceSession(str(path / "model_quant.onnx"), sess_options=opts,
                                           providers=["CPUExecutionProvider"])

    def __call__(self, samples):
        # 输入为与 Sherpa 共用的 16 kHz 归一化样本。短片段、直流和近静音不交给模型猜词。
        if samples.size < 1600 or samples.std() < 0.001:
            return ""
        bank = self._knf.OnlineFbank(self._opts)
        bank.accept_waveform(16000, (samples * 32768).tolist())
        bank.input_finished()
        n = bank.num_frames_ready
        frames = np.stack([bank.get_frame(i) for i in range(n)])
        # LFR 7/6，边界复制首尾帧。每个时间步拼为 7 × 80 维。
        indices = np.arange(0, n, 6)[:, None] + np.arange(-3, 4)
        features = frames[indices.clip(0, n - 1)].reshape(-1, 560)
        speech = (features + self._shift) * self._scale
        logits, count = self._model.run(None, {
            "speech": speech[None].astype(np.float32, copy=False),
            "speech_lengths": np.array([len(speech)], dtype=np.int32),
        })
        length = max(0, int(count.item()) - 1)  # predictor_bias
        ids = [i for i in logits[0].argmax(axis=-1) if i not in (0, 2)][:length]
        return "".join(self._tokens[i] for i in ids if i != 1 and self._tokens[i] != "<unk>").replace("@@", "").strip()
