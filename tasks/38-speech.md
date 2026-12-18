# 任务：38-speech
- 负责人：Codex 原生子代理
- 分支：agent/38-speech
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
仅对新实时转写，已识别他人发言时抑制麦路串音，保留本人轮次及未知阶段正常麦路，处理切换边界防尾音错归，避免污染 M4。游戏与麦路临时及最终文本用轻量上下文规则纠正“大龙牌→大狼牌”、验人相关明确误听，不全局替换别人等常用词。模拟验证正反例、轮换与旧数据不变。
## 涉及文件
notes/capture.py、asr/engine.py、新增对应辅助模块和测试、docs/38-speech.md、reports/38-speech.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/38-speech.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

范围补充：允许更新 notes/test_vision.py 与新需求冲突的非本人发言麦路断言，保留其他覆盖。

允许同步更新 notes/test_stage3.py 的模拟轮次以匹配发言归属，保留编辑导出覆盖。
