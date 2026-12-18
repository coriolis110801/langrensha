"""只向固定的 Mac mini 复核程序传入本段 WAV。无本地文件、自动重试或诊断输出。"""

from io import BytesIO
import json
import math
import shlex
import subprocess
from time import monotonic
import wave

import numpy as np

from notes.minimax import _exchange, _unique_object


# 固定命令，不拼接外部路径或转写内容。远端使用系统 Python 3.8。
_REMOTE = """
import os, signal, subprocess, sys, tempfile
def cancel(*_):
    raise SystemExit(1)
signal.signal(signal.SIGHUP, cancel)
signal.signal(signal.SIGTERM, cancel)
os.umask(0o077)
wav = sys.stdin.buffer.read(640045)
if not 3244 <= len(wav) <= 640044 or wav[:4] != b'RIFF' or int.from_bytes(wav[4:8], 'little') != len(wav) - 8:
    raise SystemExit(1)
with tempfile.TemporaryDirectory(prefix='lrs-asr-') as folder:
    name = os.path.join(folder, 'speech.wav')
    with open(name, 'xb') as handle:
        handle.write(wav)
    code = subprocess.run([os.path.expanduser('~/.local/bin/minimax-asr'), name],
                          stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25).returncode
raise SystemExit(code)
"""
_ARGV = ("ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", "ConnectTimeout=6", "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
         "mac-mini", "/usr/bin/python3 -I -B -c " + shlex.quote(_REMOTE))


def audible(pcm):
    return (isinstance(pcm, bytes) and 3200 <= len(pcm) <= 640000 and len(pcm) % 2 == 0
            and np.frombuffer(pcm, dtype="<i2").std() >= 33)


def _wav(pcm):
    out = BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        wav.writeframes(pcm)
    return out.getvalue()


def transcribe(pcm: bytes, *, permitted=lambda: True) -> str:
    """只接受 16 kHz 单声道 s16le 原始 PCM。失败、静音或撤销时返回空字符串。"""
    try:
        if not audible(pcm) or not permitted():
            return ""
        data = _wav(pcm)
        deadline = monotonic() + 35
        with subprocess.Popen(_ARGV, shell=False, bufsize=0, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                if not permitted():
                    proc.kill()
                    return ""
                code, output = _exchange(proc, data, deadline)
            except BaseException:
                proc.kill()
                raise
        if code or len(output) > 32768:
            return ""
        result = json.loads(output.decode("utf-8"), object_pairs_hook=_unique_object)
        text, duration = result["text"], result["duration"]
        if (type(duration) not in (float, int) or not math.isfinite(duration) or duration < 0
                or not isinstance(text, str) or len(text.encode("utf-8")) > 4096 or "\x00" in text):
            return ""
        return text.strip()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError,
            RuntimeError, subprocess.SubprocessError):
        return ""
