# 任务：05-integration
- 负责人：antigravity
- 分支：agent/05-integration
- 模型：gemini-4-hydrogen-xhigh
- 推理强度：xhigh
- 选择理由：跨模块故障与回归
## 目标及验收标准
按已定设计直接做集成测试与收尾修复。必读 docs/03-notes.md、reports/04-desk.md。只用样音验收，严禁真实采集及权限操作，禁止浏览器。1 修正演示时间过快，按每双路帧20ms monotonic节拍推进，允许暂停并有测试断言时长约5.6秒，演示提示明确样音不播出；解决现场点不指定后仍采麦的问题（live禁止清空，先暂停再清空）。检查换局勾选同意需重置，避免未选座启动，检查回归。2 去掉测试中用户绝对路径，NOTES_MODEL_DIR 环境变量可选，默认项目 .models 下。运行 python -m unittest asr.test_engine notes.tests 及适当补集成覆盖。3 提供可双击 启动发言笔记.command（chmod +x），使用项目 .venv/bin/python，umask 077，只绑定127.0.0.1:18766、单进程无自动重载、启动后打开 /notes/，已运行则只打开网页，绝不主动采集。新装说明 README 写项目 .venv python3.11 pip install -r requirements.txt -r requirements-asr.txt、capture/build.sh、模型下载解压到.models（https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2 SHA256 b3b309f7ce4a737195fcc6963ea19b0653a7d3401580af5ae0d3e284cbb71f0b）。现机全已预装，无需安装。临时库测试用 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python 和 NOTES_MODEL_DIR=/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01。不要接触已有数据；不需要重做RFC。
## 涉及文件
notes/、asr/test_engine.py、README.md、启动发言笔记.command、scripts/、.gitignore，以及 reports/05-integration.md，其他文件不可改。
## 完成后
报告写入 reports/05-integration.md，列改动、验证、遗留问题、命令和模型 ID。模糊处标 blocked。只提交允许文件，任务文件由 Lead 管理。禁止 push、删分支、改密钥/.env、操作真实数据库、启用真实录音或改系统设置。无需再派发。中文，简洁。
