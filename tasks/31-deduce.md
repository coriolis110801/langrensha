# 任务：31-deduce
- 负责人：Codex 原生子代理
- 分支：agent/31-deduce
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
单模块 notes.deduce.build_prompt(snapshot, patterns) -> str 和 parse_result(text, snapshot) -> dict，WP30 snapshot为唯一证据，patterns为下一包本地票型提示列表。固定中文指令，防对局文本注入，紧凑。要求M4在跨日逐人总结、前后说法、已投与声称投谁（区分意向与事实）、规则/身份冲突、投票关系上推理，提候选狼和反证，结合板子，证据不足不猜。返回严格JSON：players数组 {seat,summary,score:0..100整数或null,reason,counter,refs:[证据ref]}，conflicts及relations各数组 {seats:[座号],detail,refs:[]}。仅有证据玩家参与，引用须存在且与主体有关；分数是相对嫌疑非概率。排名WP33做。解析可去代码围栏；校验类型、长度、座号、引用、重复，非法内容不展示/不进入排名，缺证据宁缺毋滥，不展示thinking。模拟测试。
## 涉及文件
notes/deduce.py、notes/test_deduce.py、docs/31-deduce.md、reports/31-deduce.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/31-deduce.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
