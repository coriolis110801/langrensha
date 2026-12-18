# 任务：39-light
- 负责人：Codex 原生子代理
- 分支：agent/39-light
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
降低稳定发言期间的重复识别开销，保留每帧标签校验、换座两帧确认和投票/阶段检测原频率，优先在 NumberDetector 内只对连续已确认且完全相同的数字二值掩码与类型短暂复用 OCR 结果（不留图，只保留摘要，空帧/异常/过期/变化立即失效，定时重验）。用模拟帧量化稳定期减少的 OCR 调用数，验证变号、断帧、失败与投票回归。不要动页面、采集频率和服务。
## 涉及文件
notes/number.py、notes/test_number.py、新增对应测试、docs/11-number.md、docs/39-light.md、reports/39-light.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/39-light.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

允许适配 notes/test_short_turns.py 的调用次数断言和 notes/test_vision.py 的模拟回调，原业务覆盖保持。
