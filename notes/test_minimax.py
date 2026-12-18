"""只用模拟进程和内存管道，绝不启动 SSH。"""

import json
import os
import subprocess
import unittest
from unittest.mock import MagicMock, patch

from notes import minimax
from notes.minimax import MiniMaxError, infer


def _reply(**values):
    base = dict(ok=True, transport="gateway", provider="minimax-portal", model="MiniMax-M4",
                outputs=[{"text": "  模拟正文\n第二行  ", "extra": "私有细节"}, {"text": "忽略第二项"}])
    return json.dumps(dict(base, **values), ensure_ascii=False).encode()


class MiniMaxTests(unittest.TestCase):
    def setUp(self):
        self.spawn = self.enterContext(patch.object(minimax.subprocess, "Popen"))

    def gateway(self, output, status=0):
        # 少量虚构输出预先写入管道，真正走非阻塞收发、限量、关闭、计时路径。
        recv, send = os.pipe()
        self.received = self.enterContext(os.fdopen(recv, "rb", buffering=0))
        proc = MagicMock()
        proc.stdin = self.enterContext(os.fdopen(send, "wb", buffering=0))
        recv, send = os.pipe()
        proc.stdout = self.enterContext(os.fdopen(recv, "rb", buffering=0))
        with os.fdopen(send, "wb", buffering=0) as write:
            write.write(output)
        proc.wait.return_value = status
        proc.__enter__.return_value = proc
        self.spawn.return_value = proc
        return proc

    def error(self, match, prompt="模拟输入"):
        with self.assertRaisesRegex(MiniMaxError, match) as caught:
            infer(prompt)
        self.assertNotIn("私有细节", str(caught.exception))
        self.assertNotIn("模拟输入", str(caught.exception))

    def test_prompt_only_on_stdin_fixed_argv_and_only_first_body(self):
        proc = self.gateway(_reply())
        prompt = "  模拟输入\n' \" `文字` $(示意) ; & --local\n"
        self.assertEqual(infer(prompt), "模拟正文\n第二行")
        self.spawn.assert_called_once_with((
            "ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "mac-mini",
            "~/.openclaw/bin/openclaw infer model run --gateway --model "
            "minimax-portal/MiniMax-M4 --prompt-stdin --json",
        ), shell=False, bufsize=0, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.assertTrue(proc.stdin.closed)
        self.assertEqual(self.received.read(), prompt.encode("utf-8"))
        self.assertTrue(0 < proc.wait.call_args.kwargs["timeout"] <= 180)
        proc.kill.assert_not_called()

    def test_reject_invalid_and_oversize_input_before_start(self):
        for prompt in (None, 2, b"bytes", "", " \n\t", "\ud800"):
            self.error("输入", prompt)
        self.error("输入过长", "界" * (minimax._MAX_PROMPT // 3 + 1))
        self.spawn.assert_not_called()

    def test_reject_malformed_json_or_wrong_route(self):
        for response in (b"not json", b"[]", b"\xff", b"[]\n{}", b"[" * 1200,
                         b'{"ok": false, ' + _reply()[1:], _reply(ok=1), _reply(ok=False),
                         _reply(transport="local"), _reply(provider="other"), _reply(model="other"),
                         _reply(outputs={}), _reply(outputs=[42]), _reply(outputs=[{"text": 99}]),
                         _reply(outputs=[{"text": "私有细节"}], provider="local"), _reply(cost=float("nan"))):
            self.gateway(response)
            self.error("错误")

    def test_empty_stdout_or_empty_first_result(self):
        for response in (b"", b" \t\n", _reply(outputs=[]), _reply(outputs=[{}]),
                         _reply(outputs=[{"text": " "}, {"text": "私有细节"}])):
            self.gateway(response)
            self.error("空")

    def test_input_envelope_and_body_limits_are_utf8_bytes(self):
        output = _reply(outputs=[{"text": "中文"}])
        with patch.object(minimax, "_MAX_PROMPT", 6), patch.object(minimax, "_MAX_TEXT", 6):
            with patch.object(minimax, "_MAX_STDOUT", len(output)):
                self.gateway(output)
                self.assertEqual(infer("中文"), "中文")
            self.gateway(_reply(outputs=[{"text": "中文!"}]))
            self.error("正文过长", "中文")
            with patch.object(minimax, "_MAX_STDOUT", len(output) - 1):
                proc = self.gateway(output)
                self.error("内容过长", "中文")
                proc.kill.assert_called_once_with()

    def test_errors_do_not_echo_payload_or_remote_details(self):
        for status, message in ((255, "离线"), (1, "错误")):
            self.gateway(_reply(outputs=[{"text": "私有细节"}]), status)
            self.error(message)
        self.spawn.side_effect = OSError("私有细节")
        self.error("离线")
        self.assertEqual(self.spawn.call_count, 3)

    def test_response_after_68_seconds_within_shared_budget(self):
        proc = self.gateway(_reply())
        with patch.object(minimax, "monotonic", side_effect=[10] + [78.37] * 10):
            self.assertEqual(infer("模拟输入"), "模拟正文\n第二行")
        self.assertAlmostEqual(proc.wait.call_args.kwargs["timeout"], 111.63)
        proc.kill.assert_not_called()

    def test_timeout_includes_process_start_and_wait_and_kills_process(self):
        proc = self.gateway(_reply())
        with patch.object(minimax, "monotonic", side_effect=[10, 190]):
            self.error("超时")
        proc.kill.assert_called_once_with()
        proc = self.gateway(_reply())
        proc.wait.side_effect = subprocess.TimeoutExpired("私有细节", 5)
        with patch.object(minimax, "monotonic", side_effect=[10] + [185] * 10):
            self.error("超时")
        proc.wait.assert_called_once_with(timeout=5)
        proc.kill.assert_called_once_with()
