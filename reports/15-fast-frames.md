# 15 号码快速取帧

Codex 原生子代理，分支 `agent/15-fast-frames`，返工 0 次。任务指定 `gpt-6.3-astra`、`xhigh`，本会话未独立回显实际模型 ID 和推理强度。

新增 `capture_number_frame()`、合成测试与接口说明。仅接受固定尺寸、格式和长度的原始数据，保留标签 50 行的坐标。窄区域命令失败或响应不匹配时，先检查焦点，再通过原完整取帧接口重新校验并取图。未改动 vision、number。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_frames notes.test_number -v
git diff --cached --check
```

21 项测试通过，差异检查通过。另用同一解释器在内存中合成普通、警上、出局各 1–12 号标签，模拟设备和 OCR，36 组快速帧与完整帧经 `read_number()` 送给 OCR 的数字掩码和位数逐一相同。

未连接设备、操作游戏、录音、存图或读写真实笔记。实机性能由主会话核对，号码流程接入留给下一包。
