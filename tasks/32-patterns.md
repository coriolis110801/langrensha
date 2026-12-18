# 任务：32-patterns
- 负责人：Codex 原生子代理
- 分支：agent/32-patterns
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
单模块 notes.patterns.analyze(snapshot) -> list[dict]。按实际投票天、类型、轮次区分。找相同投票人之间多轮同投、相互投票、重投改票等，返回精简描述、seats、refs（证据来自 snapshot.votes）。避免重复/缺票/弃票造成伪同投；仅描述事实非阵营结论，控条数和长度供 build_prompt、UI用。合成测试。
## 涉及文件
notes/patterns.py、notes/test_patterns.py、docs/32-patterns.md、reports/32-patterns.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/32-patterns.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
