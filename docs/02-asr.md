# 02-asr mini-RFC

## 决定
Python 3.11。`Engine(model_dir)` 用 sherpa-onnx `OnlineRecognizer.from_zipformer2_ctc` 与 numpy 做本地中文流式识别，仅 CPU、贪心解码、`num_threads=2`、16kHz。`model_dir` 名为 `sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01`，须含 `tokens.txt` 且只有一个 int8 onnx，否则初始化失败。一个识别器；mic 与 game 各一个 stream，单线程。不存波形。

## 帧与事件
`feed(frame)` 只推进该帧 source，返回这一路的新事件。合法帧：source 为 mic 或 game，`ts_ms` 为非负整数（非布尔）且严格大于该路上一次，pcm 为 base64，解码后恰为 640 字节 s16le。否则抛 `ValueError`。样本除以 32768 转为 float32 再送入。

事件字段为 source、start_ms、end_ms、text、final。`start_ms` 是本段第一帧的 `ts_ms`，`end_ms` 是当前最后一帧的 `ts_ms` 加 20。时间只来自帧上的音频时钟，reset 不清该路时间水位。文本原样输出。相对本段上次已发文本有变化才发 `final:false`。识别器报静音端点（规则用库默认）时只发一条 `final:true` 并 reset 该 stream。本段送满 20 秒样本时，先补尾部静音并读完解码，时间戳不计补零，只发一条 `final:true`，再换新 stream。空文本不发事件。

`flush()` 对两路未完结输入补尾部静音并读完解码，时间戳不计补零；有文本则各发 `final:true`，然后换新 stream。模型保持加载，之后可以继续 `feed`。

## 实现范围
依赖和模型由 Lead 放到指定 `.venv` 与 `.models/`。实现时写双路隔离测试和 `python -m asr <model_dir>`：标准输入每行一帧，标准输出每行一事件，输入结束时 `flush`。坏行失败并写 stderr，退出码 1。

## blocked
无。
