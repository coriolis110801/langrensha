# 任务：34-analyst
- 负责人：Codex 原生子代理
- 分支：agent/34-analyst
- 模型：gpt-6.3-astra
- 推理强度：medium
- 选择理由：界面范围明确
## 目标与验收
依照WP33接口在现有笔记页提供易用的“AI 分析”面板，风格一致，手机不溢出。单独测试按钮可在未开局时使用虚构演示，明确调用 MiniMax M4，用真实额度。真实分析默认关，须按局单独确认有权将处理后的本局已结束转写（含自己，可能残留个人信息）、票型、板子和说法经Mac mini发给 MiniMax，注明费用、只作推测。开关与录音独立。运行页定期poll，切局、隐藏、离开停止并清空旧结果，避免重复定时、旧响应，错误可手动重试。实时显示更新状态、可疑排名（非概率）、每座位摘要、理由与反证、矛盾/投票关系、引用定位原文；缺证据不填充。textContent安全展示，保留原快捷键、板子等功能。模拟测试。 现场M4约68秒，等待态显示“后台分析中，可能要一两分钟”，更新前区分stale与新证据，本地票型应立即可见。只运行一次演示，切换笔记内部tab不必停，隐藏浏览器停。
## 涉及文件
notes/templates/notes/index.html、notes/test_analyst.py、docs/34-analyst.md、reports/34-analyst.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/34-analyst.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
