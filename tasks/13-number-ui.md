# 任务：一键开启发言号码识别，取消手动标记头像
- 负责人：Codex 原生子代理
- 分支：agent/13-number-ui
- 模型：gpt-6.3-astra
- 推理强度：medium
- 选择理由：界面范围明确
## 目标
一键开启发言号码识别，取消手动标记头像
## 涉及文件
notes/templates/notes/index.html，reports/13-number-ui.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 前端移除头像校准及相关预览和弹窗代码，当前发言人旁给按钮 id=vision-number 文案「开启号码识别」，点击后 op=number，复用 tick、reuse、disable 和原防并发手动优先机制，保留 vision-status/vision-reuse/vision-disable 控件ID。清楚区分等待、已识别座号、暂停、异常。用户主动开启，录音独立。识别中说明需 MuMu 竖屏显示【N号】发言中。简洁，窄屏兼容，原功能快捷键正常。检查脚本语法。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
