# WP39 稳定发言期间的号码识别

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/39-light`。

- 每帧校验完整发言标签。连续两次独立 OCR 同号且掩码、尺寸、位数和类型完全一致后，在同一检测器内短暂复用。有效期选为 1 秒，命中不续期。只保留摘要和必要状态，未修改取帧、页面、投票、阶段或服务。
- 按 250 毫秒间隔模拟 10 秒稳定的警上 11 号发言，共 40 帧。优化前后标签检查均为 40 次，模拟 OCR 调用从 40 次降为 11 次，减少 29 次（72.5%）。数值反映该合成输入的调用次数，未测实际 CPU 或电量。
- 65 项离线测试通过。覆盖单像素变化、标签类型、缺字、变号、短发言、长间隔、重验不一致、超时、会话隔离、人工优先、阶段和投票。部分 HTTP 错误为预期的模拟拒绝请求。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_number notes.test_short_turns notes.test_phases.LabelTests notes.test_phases.PhaseTests notes.test_ballots notes.test_stage3 notes.test_timeline notes.test_vision
git diff --cached --check
```

仅使用模拟画面、时钟、OCR 和隔离测试库。无真实设备、联网或运行中对局操作。实际画面变化越频繁，复用次数越少。
