# 任务：33-insights
- 负责人：Codex 原生子代理
- 分支：agent/33-insights
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
跨模块串联WP29-32。仅localhost、CSRF保护 POST /notes/analysis/ JSON，默认不发送；每局显式enable且同意→随机内存token，只有该页有token且主动poll才触发（支持disable、刷新），无token/非当前局/换局/关闭不再发送；旧响应不得污染，已发无法撤回。仅从服务端真实state生成snapshot，无任意外部prompt。只在新完结发言、票组、说法或更正等证据变化时自动分析，防重复、单飞、最短间隔、同输入失败不无限重试、后台线程合并变化、不占动作/db锁等待IO；状态结果只存内存，过期丢弃。单独支持 demo 固定虚构对局独立调用无需开启录音或真实分析，真实调用须显式确认。返回更新状态、错误、按嫌疑排序的玩家、冲突、关系、票型、可查引用（源与原文）、更新时刻/截断提示。无证据不调用，不向无依据者打分，安全降级。文档给前端精确字段，临时库/模拟网关测试并发隔离和正常链路。 演示局设计：第1天7号说准备投3号、实投9号，次日7号明确说“我昨天放逐投的是3号”，另加11号连续随7号两轮同投和少量其他票，验证矛盾引用及关系。走实际snapshot，演示不读用户局。后台取证不能刷新采音心跳，勿持全局锁阻塞页面/识别。
## 涉及文件
当前只写 ≤1 页 docs/33-insights.md mini-RFC 和 reports/33-insights.md，审核通过再实现。后续实现范围：notes/{insights,views,urls,test_insights}.py、docs/33-insights.md、reports/33-insights.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/33-insights.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

## Lead 审核意见
RFC 通过，按此实施。避免同输入循环触发和长局新证据使结果一直看不见；演示也需要页面显式点击。token不落盘，关闭/结束/换局后阻止新调用。

## Lead 审核意见
## 返工意见 1
真实模拟局在默认 M4 调用两次60秒超时，临时放宽到180秒后68.37秒答对。新增范围 notes/minimax.py、notes/test_minimax.py、docs/29-minimax.md、notes/deduce.py、notes/test_deduce.py、docs/31-deduce.md。把总预算调至180秒，保持网关命令原样。为控制延迟，模型仍须考虑每个玩家，但无发言或说法且无异常、仅有普通票的无评分座可略过，其投票继续由本地面板和玩家档案展示。优先精简回复，不改接口。保持原强度，快速验证提交。
