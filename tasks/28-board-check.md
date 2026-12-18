# 任务：第四阶段两板端到端验收与说明
- 负责人：Codex 原生子代理
- 分支：agent/28-board-check
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
第四阶段两板端到端验收与说明
## 涉及文件
notes/test_board_flow.py、README.md，reports/28-board-check.md。只改列出的文件。先读相关代码、docs/20-timeline.md 及相关接口文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 用临时库与合成 OCR 文字框、模拟帧，走实际页面接口，从 inspect 双帧到归档与导出，含镜隐查验和奇迹赠送说法、手动纠正、未支持板、旧局隔离；音频入口不得调用。补 README 用法、板名识别和手动记说法的界限、非实战准确率。主代理另跑全量和真实观战。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。

## 返工意见
全量回归发现 notes.tests.NotesTest.test_routes_localhost_csrf_and_empty_state 未更新空局响应断言。允许额外修改 notes/tests.py，仅补精确的 board、claims、warnings 空值断言。运行该用例及 WP28，更新报告。仍用原模型 xhigh，涉及跨模块回归。
