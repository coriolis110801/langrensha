"""通过固定 SSH 入口同步调用 MiniMax。由后台任务调用，禁止向日志写入正文。"""

import json
import os
import selectors
import subprocess
from time import monotonic

_ARGV = (
    "ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "mac-mini",
    "~/.openclaw/bin/openclaw infer model run --gateway --model "
    "minimax-portal/MiniMax-M4 --prompt-stdin --json",
)
_MAX_PROMPT = 256 * 1024
_MAX_STDOUT = 1024 * 1024
_MAX_TEXT = 128 * 1024


class MiniMaxError(RuntimeError):
    """可展示给用户的固定错误。"""


def _remaining(deadline):
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def _exchange(proc, data, deadline):
    # 同时写提示和读结果。边读边限量，避免先在内存中接收任意大的响应。
    pending = memoryview(data)
    output = bytearray()
    with selectors.DefaultSelector() as selector:
        for pipe, event in ((proc.stdin, selectors.EVENT_WRITE), (proc.stdout, selectors.EVENT_READ)):
            os.set_blocking(pipe.fileno(), False)
            selector.register(pipe, event)
        while selector.get_map():
            events = selector.select(_remaining(deadline))
            if not events:
                raise TimeoutError
            for key, event in events:
                if event == selectors.EVENT_WRITE:
                    count = proc.stdin.write(pending[:65536])
                    if count:
                        pending = pending[count:]
                    if not pending:
                        selector.unregister(proc.stdin)
                        proc.stdin.close()
                else:
                    chunk = proc.stdout.read(min(65536, _MAX_STDOUT + 1 - len(output)))
                    if chunk == b"":
                        selector.unregister(proc.stdout)
                    elif chunk:
                        output.extend(chunk)
                        if len(output) > _MAX_STDOUT:
                            raise MiniMaxError("MiniMax 返回内容过长")
    return proc.wait(timeout=_remaining(deadline)), output


def _request(data, deadline):
    with subprocess.Popen(_ARGV, shell=False, bufsize=0, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            return _exchange(proc, data, deadline)
        except BaseException:
            proc.kill()
            raise


def _unique_object(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError
    return values


def _invalid_constant(value):
    # JSON 不允许 NaN、Infinity 和 -Infinity。
    raise ValueError


def _text(output):
    if not output.strip():
        raise MiniMaxError("MiniMax 返回为空")
    try:
        result = json.loads(output.decode("utf-8"), object_pairs_hook=_unique_object,
                            parse_constant=_invalid_constant)
        if not (isinstance(result, dict) and result.get("ok") is True
                and result.get("transport") == "gateway"
                and result.get("provider") == "minimax-portal"
                and result.get("model") == "MiniMax-M4"):
            raise ValueError
        rows = result.get("outputs")
        if not isinstance(rows, list) or (rows and not isinstance(rows[0], dict)):
            raise ValueError
        text = rows[0].get("text") if rows else None
        if text is None or (isinstance(text, str) and not text.strip()):
            raise MiniMaxError("MiniMax 返回正文为空")
        if not isinstance(text, str):
            raise ValueError
        if len(text.encode("utf-8")) > _MAX_TEXT:
            raise MiniMaxError("MiniMax 返回正文过长")
        return text.strip()
    except (ValueError, RecursionError):
        raise MiniMaxError("MiniMax 返回格式或模型错误") from None


def infer(prompt: str) -> str:
    """只接受非空 UTF-8 文本，返回网关第一项正文。总时限 180 秒。"""
    deadline = monotonic() + 180
    if not isinstance(prompt, str):
        raise MiniMaxError("MiniMax 输入须为非空文本")
    if len(prompt) > _MAX_PROMPT:
        raise MiniMaxError("MiniMax 输入过长")
    if not prompt.strip():
        raise MiniMaxError("MiniMax 输入须为非空文本")
    try:
        data = prompt.encode("utf-8")
        if len(data) > _MAX_PROMPT:
            raise MiniMaxError("MiniMax 输入过长")
        status, output = _request(data, deadline)
        if status == 255:
            raise MiniMaxError("MiniMax 网关离线或无法连接")
        if status:
            raise MiniMaxError("MiniMax 调用错误")
        answer = _text(output)
        _remaining(deadline)
        return answer
    except UnicodeEncodeError:
        raise MiniMaxError("MiniMax 输入编码错误") from None
    except (TimeoutError, subprocess.TimeoutExpired):
        raise MiniMaxError("MiniMax 请求超时") from None
    except (OSError, subprocess.SubprocessError):
        raise MiniMaxError("MiniMax 网关离线或无法连接") from None
