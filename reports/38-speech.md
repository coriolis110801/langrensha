# WP38 实时转写修正

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/38-speech`。

- 采集和发布时按当前座位限制麦路。换人前结清旧段，丢弃跨界排队帧，清流失败时暂停。纠词放在实时文字发布处，临时和最终文本使用同一规则，通用 ASR、演示、旧稿、手工编辑保持原样。
- 按补充范围同步调整两处模拟麦路归属断言，保留原有切换、编辑和导出覆盖。新增模拟轮换、旧帧、清流异常、M4 本地证据快照、误听正反例和历史保留测试。
- 以下命令执行通过，共 32 项。部分 HTTP 错误为预期的模拟拒绝请求。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_speech notes.test_vision notes.test_stage3 notes.test_timeline
git diff --cached --check
```

只用模拟输入与隔离测试库，未连接设备、采音、运行服务或调用外部模型。当前对局和旧记录未改动。识别延迟及交接处短音可能导致串音或漏字，详见 [使用说明](../docs/38-speech.md)。
