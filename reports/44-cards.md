# WP44 每人每轮一张发言卡片

Codex 原生子代理，gpt-6.3-astra，xhigh。分支 `agent/44-cards`，返工 0 次。

时间线和玩家页按局、天、轮、阶段及座号归并，按首次发言排序。遗言独立显示，未绑定片段逐条保留。卡片显示起止时间、累计时长、转写和手记。重叠区间只计一次，间隙不计，观察仅计到最近确认时刻。本人同序号双路有字时优先显示麦稿，两路原文和逐段修改均在折叠区，轮询保留展开状态。

AI 优先取实时战况的观点，其次取玩家摘要。只在本局分析会话中显示全部引用能和本卡已结束发言及原文对应的结果。跨轮、混合证据、脱敏或截短后无法核对的摘要省略。未增加请求，未改存储、导出或采集流程。

## 验收

在隔离工作区运行如下命令，原有 6 项和新增 3 项全部通过。仅用 Node 内存 DOM、模拟时钟、请求和虚构数据，未打开真实页面、连接设备或访问对局。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_analyst notes.test_quickstart notes.test_desk
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_cards
git diff --cached --check
```

模拟覆盖多段、跨阶段、跨轮次及天数、未绑定、排序、时长、仅观察、本人双路、筛选、玩家页、逐段编辑参数、原文与复核来源、轮询更新、展开状态、AI 引用和切局隔离。未做真实对局或浏览器视觉检验。
