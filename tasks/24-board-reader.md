# 任务：识别 MuMu 游戏顶部的12人板子名
- 负责人：Codex 原生子代理
- 分支：agent/24-board-reader
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
识别 MuMu 游戏顶部的12人板子名
## 涉及文件
notes/board_reader.py、notes/test_board_reader.py、docs/24-board-reader.md，reports/24-board-reader.md。只改列出的文件。先读相关代码、docs/20-timeline.md 及相关接口文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 独立模块 read_board(image) -> '镜隐迷踪' 或 '奇迹商人' 或 'unsupported'（完整明确其他12人板子名）或 None（不明确）。使用已有 notes.local_ocr.recognize_text 内存识别，游戏竖屏归一1440×2560，右上板名约 x 920-1270 y 104-180（450×800图约x290-397 y33-55）。只接受 12人+完整板名，支持安全的空格、全角、同一行拆字，避免近似猜测，避免聊天、公告、低置信噪声；必要时白字增强。窗口禁止或识别不可用不误记。合成单测。主代理在下一包接入并双帧确认。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
