# 03-notes 报告

## 改动
实现本机笔记，不进 `INSTALLED_APPS`。`werewolf_game/urls.py` 只挂了 `notes/`。

- `GET /notes/` 用独立模板引擎找 `notes/templates/notes/index.html`（模板属 WP04，本次不创建），并下发 CSRF cookie。
- `GET /notes/state/` 可轮询，缺省最新一局，`?game_id=` 取历史；查询同时作为心跳。
- `POST /notes/action/` 收 JSON，`X-CSRFToken`。`request_id` + `op` 幂等：相同哈希重放已存状态和正文，不同哈希 409 且不覆盖。失败也落库。
- `GET /notes/export/?game_id=` 下载 `notes-<id>.md`，缺参数 400。
- 独立 sqlite，默认 `BASE_DIR/.notes/history.sqlite3`，`NOTES_DB` 可改。不写音频列，不碰 `db.sqlite3`。
- 非 `127.0.0.1` / `::1` 返回 403，不看 `X-Forwarded-For`。
- 选座后才可 `start` / `resume`。暂停保留座位。下一天 / 下一轮先暂停再清空选座；原先 idle 则保持 idle。空麦克风段关闭时删除。未选座不采集游戏路。
- 真实采集无人轮询超过 60 秒自动暂停。停止先关 stdin，短超时后 SIGTERM。stderr 诊断不展示；非零退出按退出码写固定错误。启动失败不改 status。
- 演示走真实 Engine，`test_wavs/0.wav` 进麦克风、`1.wav` 进游戏路。可在 paused 重启；未指定座位时默认非本人。自然结束后 paused 并保留座位。导出首行是「演示」。
- 进程再起时，库里的 live 改为 paused，未闭合空麦克风删除，其余未闭合段用启动时刻补结束时间，已存文字保留。
- `docs/03-notes.md` 与上述接口对齐。

## 验证
`/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.tests -v`

6 项全部通过（约 5.2 秒）。覆盖本机与 CSRF、空状态、座位校验、幂等与 409、编辑与崩溃恢复、表结构无音频列、假采集进程的换座 / 暂停 / 心跳 / 恢复、退出码 2 不展示 stderr 且重放不重启、演示双路转写与导出。测试库在临时目录，`CAPTURE_BIN` 不指向真实 `Capture.app`。结束后仓库里没有 `db.sqlite3`，也没有 `.notes/history.sqlite3`。

`GET /notes/` 在缺少 WP04 模板时抛出 `TemplateDoesNotExist`，测试按此断言。

## 遗留
WP04 尚未提供 `notes/templates/notes/index.html`，页面还不能渲染。本 worktree 没有编好的 `Capture.app`，也没有 `.models`。真实麦克风和系统音频未测。

blocked：无。

## 命令与模型
- `"/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python" -m unittest notes.tests -v`

模型 ID：grok-4.7-xhigh
