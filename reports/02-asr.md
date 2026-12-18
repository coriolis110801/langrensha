# 02-asr 报告

## 改动
新增 `docs/02-asr.md`，一页 mini-RFC，供审核。未写 `asr/`，未加依赖，未下载模型。

`Engine(model_dir)` 共享一个 `OnlineRecognizer.from_zipformer2_ctc`，mic 与 game 各一个 stream。`feed` 接收捕获帧并返回事件，`flush` 结算两路后可继续。事件使用帧上的 Unix 毫秒。包含临时结果、库默认静音端点、满 20 秒切分和强制结算。非法帧抛 `ValueError`。不保存波形。

## 验证
已读 `docs/01-capture.md`。`docs/02-asr.md` 汉字数为 300，篇幅一页。未联网，未录音，未改系统设置。

## 遗留
审核通过前不实现。依赖、模型、双路测试和 CLI 留到下一阶段。虚拟环境与模型由 Lead 安装。

blocked：无。

## 命令与模型
- 阅读 `docs/01-capture.md`
- `python3` 统计 `docs/02-asr.md` 汉字数

模型 ID：grok-4.7-xhigh
