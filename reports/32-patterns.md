# WP32 本地票型提示

执行者为 Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`，分支 `agent/32-patterns`。

新增正式票分析、模拟测试和使用说明。按天、票种和轮次区分同投、互投及相邻轮改票。只列可回查的事实，最多 9 项。未联网、读取真实记录或操作设备。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_patterns notes.test_evidence notes.test_deduce
git diff --cached --check
```

20 项离线测试通过，含 6 项票型测试。覆盖重复、冲突、缺票、弃票、跨天、跨票种、缺轮和引用校验。输入截断时只能分析仍有明确记录的投票。无阻塞。
