# 任务：21-archive
- 负责人：Codex 原生子代理
- 分支：agent/21-archive
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
串联 timeline.save_ballots、state、action、Markdown。持久化明确投票，按局/天/警长或放逐/独立轮次/投票人去重，重复画面与跨天回看不重复、不能冲掉手工更正；未知不等于弃票，冲突和天/轮不明留待核对，不能把历史公告塞进当前天；只有可信当前投票上下文才能辅助，明确票型详情优先。标识平票/重投，明确弃票0。支持手工补记更正投票与处理待核对。按玩家汇总每次发言（轮次、时间、阶段、转写、笔记；未采音仅观察时间，避免与转写重复）、投给谁、谁投他，含我的发言，state提供前端查询，导出带上，兼容旧局、不改旧文本。沿用 action 幂等和校验。附模拟测试文档。
## 涉及文件
当前只写 ≤1 页 docs/21-archive.md mini-RFC 和 reports/21-archive.md，审核通过再实现。后续实现范围：notes/{db,service,timeline,archive,test_archive}.py及必要相关测试、docs/21-archive.md、reports/21-archive.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。测试限模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/21-archive.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

## Lead 审核意见
通过，按 RFC 实施。补充精确字段类型及示例，便于前端接入。相同手工目标不要再冒出待核对；空麦有手记时保留。
