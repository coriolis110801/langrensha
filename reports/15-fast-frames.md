# 15 号码快速取帧

Codex 原生子代理，分支 `agent/15-fast-frames`，返工 0 次。任务指定 `gpt-6.3-astra`、`xhigh`，本会话未独立回显实际模型 ID 和推理强度。

新增 `capture_number_frame()`、合成测试与接口说明。仅接受固定尺寸、格式和长度的原始数据，保留标签 50 行的坐标。窄区域命令失败或响应不匹配时，先检查焦点，再通过原完整取帧接口重新校验并取图。未改动 vision、number。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_frames notes.test_number -v
git diff --cached --check
```

21 项测试通过，差异检查通过。另用同一解释器在内存中合成普通、警上、出局各 1–12 号标签，模拟设备和 OCR，36 组快速帧与完整帧经 `read_number()` 送给 OCR 的数字掩码和位数逐一相同。

未连接设备、操作游戏、录音、存图或读写真实笔记。实机性能由主会话核对，号码流程接入留给下一包。

## 返工 1

按主会话反馈，toybox 的 `head -c 16` 会额外消耗 4080 字节，导致偏移 1020 个像素。改用 `dd bs=16 count=1 2>/dev/null` 取头，保留原长度、格式、焦点和回退检查。同步说明和固定命令断言，增加缺失整个头部的回退用例。执行者仍为 Codex 原生子代理，指定模型与强度同上，未独立核实。

重跑上列命令，21 项测试及差异检查通过。另用同一解释器在内存构造逐像素递增的数据，去掉命令的 `screencap |` 前缀后交给本机 `/bin/sh -c`，输出的 288,016 字节与头部及第 1536–1585 行逐字节一致。未连接设备。
