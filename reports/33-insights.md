# WP33 后台分析

执行者为 Codex 原生子代理，模型 `gpt-6.3-astra`，强度 `xhigh`，分支 `agent/33-insights`。当前只提交方案与本报告，待审核后实现。

已用 `cat` 和 `rg` 核对任务、docs/29–32、notes/views.py、urls.py、service.py 及各摘要与证据入口。正常 state 会刷新采音心跳，故后台取证须绕开该副作用。用 `git diff --cached --check` 检查文档。本次未联网、执行模型调用、操作设备或访问真实笔记。无阻塞。

## 实现和复核

Lead 批准后接入 `/notes/analysis/`，新增后台单飞调度、按局授权、快照去重、错误降级和引用查询。默认不发送。旧结果仅在追加证据时保留并标记待更新，更正与撤回会失效。演示专用 `demo_snapshot()` 只使用固定虚构输入。返工 0 次。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_insights notes.test_minimax notes.test_evidence notes.test_deduce notes.test_patterns -q
git diff --cached --check
```

37 项全过，其中 10 项为新增 Django 接口和后台联调测试。覆盖本机和 CSRF 限制、授权、关闭、换局、过期、无证据、同输入失败停重试、单飞、长局截断、旧结果、手动修正、票型和引用。取证期间禁止调用采音心跳，模型等待期间核对动作锁与数据库锁均可用。未访问真实设备、真实笔记、网络或模型，未推送。授权页面和远端实测另行验收。
