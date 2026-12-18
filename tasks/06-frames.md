# 任务：通过 MuMu 自带 mumutool info all 唯一运行实例 adb_port 与自带 adb 读前台 com.netease.lrs 画面
- 负责人：Codex 原生子代理
- 分支：agent/06-frames
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
通过 MuMu 自带 mumutool info all 唯一运行实例 adb_port 与自带 adb 读前台 com.netease.lrs 画面
## 涉及文件
notes/frames.py、notes/test_frames.py、requirements.txt、docs/06-frames.md，reports/06-frames.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 提供 capture_frame() 返回 PIL RGB，FrameError 中文提示。只用受限回环地址、命令超时、前后核对焦点、异常拒绝、内存处理、单测。首版只支持竖屏。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
