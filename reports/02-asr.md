# 02-asr 报告

## 改动
新增 `asr/engine.py`。`Engine(model_dir)` 加载一个 CPU、贪心、`num_threads=2` 的 Zipformer2 CTC 识别器，mic 与 game 各一个 stream。`feed` 只推进该帧来源；非法帧抛 `ValueError`，且不移动时间水位。样本按 32768 转为 float32。事件时间只用帧上的 Unix 毫秒：`start_ms` 为本段第一帧，`end_ms` 为当前最后一帧加 20。文本有变化才发临时结果。静音端点用库默认规则，只发一条 `final:true` 后 reset。满 20 秒样本，以及 `flush`，先补 0.66 秒尾静音并读完解码，时间戳不计补零，有文本则发一条 `final:true`，再换新 stream。空文本不发事件。不保存波形。

`python -m asr <model_dir>` 从 stdin 逐行读帧，向 stdout 逐行写事件，输入结束时 `flush`。坏行写 stderr，退出码 1。

`requirements-asr.txt` 固定 `sherpa-onnx==1.12.39` 与 `numpy==2.4.6`。`docs/02-asr.md` 写上尾静音和换新 stream。测试在 `asr/test_engine.py`。

## 验证
使用 Lead 已安装的虚拟环境和模型，未重新下载。`asr.test_engine` 6 项通过：

- 错误目录、缺 tokens、非 int8、两个 int8 均在加载前失败
- 坏帧抛 `ValueError`，不推进该路时钟；两路时钟互不影响
- 0.wav 与 1.wav 交错送入，临时结果不串路；`flush` 先 mic 后 game，mic 含「感兴趣」，game 以「表现」结尾；结算后可继续，水位仍保留
- 语音后的静音触发端点并 reset，下一段 `start_ms` 从新帧起，能认出后半句
- 满 20 秒只发一条 final，`end_ms - start_ms == 20000`，结尾仍是「表现」；下一段从 20000 起
- CLI 正常输出、空输入、坏行、空行、缺参数、错误目录

未开录音，未改系统设置。

## 遗留
未与 `capture` 对接，没有跑真实麦克风或系统音频。端点阈值保持 sherpa-onnx 1.12.39 的库默认值。

blocked：无。

## 命令与模型
- `/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest asr.test_engine -v`

模型 ID：grok-4.7-xhigh
