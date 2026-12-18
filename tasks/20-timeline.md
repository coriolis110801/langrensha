# 任务：20-timeline
- 负责人：Codex 原生子代理
- 分支：agent/20-timeline
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
串联当前天数、轮次、阶段与发言时间。保留原 tick 双帧快通道，用 confirmed_kind(election/day/last_words) 自动标警上/警下/遗言。新增独立慢通道 vision op=inspect(game_id, token)，仅在号码模式运行，单飞、旧会话失效，慢 OCR 不阻塞快通道；调用 read_phase、read_ballots，仅内存。当前横幅与天数连续2帧确认，天数不倒退，切天重置轮次，投票中按明确发言上下文区分；发言→投票→再发言自动进轮，回看旧票不改变当前阶段。天数/阶段/同号换阶段时切段应复用 flush/hold 与事务，live 段带阶段，未录音也记录观察到的发言人起止/时长（单独表，不能伪造转写，识别关闭/会话失效等及时收口，意外离开用最近观测时刻），防重复和跨局。保留手动操作和历史兼容。state 给出当前阶段和时间线，提供手动设置天轮阶段接口。为 WP21 留同事务 save_ballots 占位回调和集成说明，传递本次读票及可靠上下文，WP21具体持久化投票/纠错/档案/导出。测试不回归。 现场实测 read_phase 对「第4晚」没识别，recognize_text返回第、4、晚，补充明确第N晚为night，不提前归白天。
## 涉及文件
当前只写 ≤1 页 docs/20-timeline.md mini-RFC 和 reports/20-timeline.md，审核通过再实现。后续实现范围：notes/{db,service,vision,timeline,test_timeline}.py 及必要相关模拟测试、notes/phases.py、docs/20-timeline.md、reports/20-timeline.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。测试限模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/20-timeline.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

## Lead 审核意见
方案通过，按 RFC 实施。警长票和放逐票独立编号，普通警上→选警长→警下仍为第1轮，只有同类投票后同类再发言（PK）才进轮。inspect 不要求 seq。遇到刚进第N天（N>1）已确认发言、稍后双帧读天数，注意避免虚构第1天发言。
