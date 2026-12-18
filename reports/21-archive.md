# WP21 投票与玩家档案

Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`，分支 `agent/21-archive`。方案提交 `7fb9ae2`，经 Lead 审核后实施。

新增单局投票去重和冲突待核对，支持手工补记、清除、纠正、采纳和忽略。接入原事务、state、action 和 Markdown。档案包含本人发言、观察时间、转写和手记、投出与收到的正式票。空麦有手记时保留，座位未绑定的旧段只保留在原列表。接口及示例见 docs/21-archive.md。

在独立工作区使用内存库和临时库，以下测试共 35 项均通过。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_archive notes.test_ballots notes.test_timeline notes.tests.NotesTest.test_routes_localhost_csrf_and_empty_state notes.tests.NotesTest.test_turn_rules_edit_recover_and_schema
git diff --cached --check
```

另以临时 Python 进程设置 TZ 为 Asia/Shanghai，确认 Markdown 依据系统 Europe/London 时区输出冬季 06:21 和 UTC+0000。未操作设备、运行真实采集或写入实际对局。无法确认天轮的记录须人工核对。部分重合的历史票不会自动拼入今天。无阻塞。
