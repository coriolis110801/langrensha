# 任务：集成回归与号码识别使用说明
- 负责人：Codex 原生子代理
- 分支：agent/14-number-check
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
集成回归与号码识别使用说明
## 涉及文件
notes/test_number_flow.py、README.md，reports/14-number-check.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 替换 README 中旧校准指引为直读、依赖、限制和手动接管，临时库走页面接口，用 test_number._frame 合成图+真正本机Tesseract（缺失时跳过依赖用例），普通和警上，11→10→9、无发言、手动优先、关闭，验证未启音频。真机由主代理独立执行，不触设备。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
