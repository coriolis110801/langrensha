# 03-notes 报告

## 改动
新增 `docs/03-notes.md`，一页 mini-RFC，供审核。未写 `notes/`，未改 `werewolf_game/urls.py`，未加模板。

`GET /notes/` 渲染 WP04 的 `notes/index.html`。`GET /notes/state/` 可轮询，并能按 `game_id` 取历史。`POST /notes/action/` 收 JSON，带 CSRF，写操作以 `request_id` 幂等。`GET /notes/export/` 下载 Markdown。库是独立 sqlite，默认 `BASE_DIR/.notes/history.sqlite3`，`NOTES_DB` 可改路径，不碰原库。本次同意后才启动 `Capture run`；演示用模型里的 `test_wavs/0.wav` 与 `1.wav` 走真实 Engine，并标明演示。终稿立即落库，崩溃只恢复已存文字。

## 验证
已读 `docs/01-capture.md`、`docs/02-asr.md`、`werewolf_game/urls.py`。现有路由只有 admin 与 inference。RFC 里的状态 JSON、动作示例和成功体都能被 `json.loads` 解析。汉字 403，源文件 26 行；按 78 列折行约 58 行，状态 JSON 占 7 行。对照 `docs/01-capture.md` 的汉字 357、折行 40。未实现，未启动 runserver，未录音，未改系统设置，未打开数据库。

## 遗留
审核通过前不实现。本 worktree 没有 `.models`，02 的模型在主仓库 `.models/`。默认路径按任务写为 `BASE_DIR/.models/...`，目录不存在时只写 `error`，不下载。

blocked：无。

## 命令与模型
- 阅读 `docs/01-capture.md`、`docs/02-asr.md`、`werewolf_game/urls.py`
- `python3` 统计 `docs/03-notes.md` 的汉字和折行，并解析其中的 JSON 示例

模型 ID：grok-4.7-xhigh
