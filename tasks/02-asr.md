# 任务：02-asr
- 负责人：cursor
- 分支：agent/02-asr
- 模型：grok-4.7-xhigh
- 推理强度：xhigh
- 选择理由：双路并发与性能
## 目标及验收标准
必读 docs/01-capture.md。仅一页设计先写，限 300 汉字，不调研不调用网络，立刻提交。设计已定：Python 3.11 sherpa-onnx OnlineRecognizer.from_zipformer2_ctc + numpy 本地中文流式，模型 sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01。asr/engine.py 提供 Engine(model_dir) 共享模型两个独立 stream，feed(frame:dict) 接捕获帧返回事件列表，flush() 结束两路并可继续；事件 {source:mic|game,start_ms,end_ms,text,final:bool}，Unix毫秒，按音频时钟，含临时更新、静音端点/长段切分及强制结算，异常格式明确失败，不存音频。后续 Lead 负责下载依赖和模型，放在 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv 和 .models/上述模型名。实现时需双路测试、简单 CLI stdin→stdout。
## 涉及文件
当前仅写不超过一页的 docs/02-asr.md mini-RFC 和 reports/02-asr.md，禁止实现。审核通过后实现范围为 asr/、docs/02-asr.md、requirements-asr.txt，以及 reports/02-asr.md，其他文件不可改。
## 完成后
报告写入 reports/02-asr.md，列改动、验证、遗留问题、命令和模型 ID。模糊处标 blocked。只提交允许文件，任务文件由 Lead 管理。禁止 push、删分支、改密钥/.env、操作真实数据库、启用真实录音或改系统设置。无需再派发。中文，简洁。
