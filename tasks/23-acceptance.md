# 任务：23-acceptance
- 负责人：Codex 原生子代理
- 分支：agent/23-acceptance
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
第三阶段收尾。用隔离临时数据库和 Django Client 做跨模块端到端自动化回归，包括合成标签→警上/选警长/警下/放逐/重投/切天、详情回看和公告、档案和导出、模拟转写与手工更正，禁采音和真实画面。README 更新启动依赖（./ocr/build.sh）、操作和边界、隐私说明。检查原有流程兼容；Lead 会单独用实际游戏观战验证和写结果。
## 涉及文件
README.md、notes/test_stage3.py、docs/23-acceptance.md、reports/23-acceptance.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。测试限模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/23-acceptance.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
