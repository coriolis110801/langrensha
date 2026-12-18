# 任务：35-analysis-check
- 负责人：Codex 原生子代理
- 分支：agent/35-analysis-check
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
收尾模拟集成测试和 README。用隔离库 Django Client 模拟转写发言、板子、投票→分析→更正/新增→异步刷新，mock SSH 网关响应，覆盖失效、引用、隐私、不录音。README 文档明确 Mac mini OpenClaw OAuth M4 调用和操作入口、演示和实局差异、隐私/流量和已知局限。Lead 会用独立的全虚构样例实调 M4。
## 涉及文件
README.md、notes/test_analysis_flow.py、docs/35-analysis-check.md、reports/35-analysis-check.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/35-analysis-check.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
