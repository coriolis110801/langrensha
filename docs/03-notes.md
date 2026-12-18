# 03-notes mini-RFC

## 决定
独立 sqlite3，默认 `BASE_DIR/.notes/history.sqlite3`，`NOTES_DB` 可改路径。不碰 `db.sqlite3` 与 inference 表。非 `127.0.0.1`/`::1` 为 403。`runserver --noreload 127.0.0.1:8000`，一把锁，锁外等 flush；`Engine` 只在采集线程。不存音频，不改系统设置，不自动采集。

`urls.py` 只挂 `notes/`。`GET /notes/` 渲染 `notes/templates/notes/index.html`（WP04，不改 settings）并下发 CSRF cookie。`GET /notes/state/` 可轮询，`?game_id=` 取该局，缺省最新局。`POST /notes/action/` 要 `X-CSRFToken`。`GET /notes/export/?game_id=` 下载 `notes-<id>.md`，缺参 400。

## 写操作
`request_id`（1–64 字）加 `op`。键排序、紧凑、UTF-8 的 JSON 做 SHA-256，与改动同一事务：同则重放，异则 409。失败 `{"ok":false,"error":"原因"}`。状态不符 400，未知局 404。座位为整数 1–12，布尔不算。`new_game` 得 idle、第 1 天第 1 轮、未选座。已有 live 则拒绝再开和再启动。`start`/`start_demo` 只从 idle，`resume` 只从 paused 的实采；都要本次 `consent:true`。`mode` 定为 `live` 或 `demo`，互斥。`pause` 只从 live。`next_day` 天加一、轮回 1，`next_round` 只加轮，都清座。`stop` 后只许 `edit`、查阅、导出。`edit` 只改已结束段的座位、文字、手记；mic 座位锁定为我的。`select` 的 `seat` 可为 null。

## 状态 JSON
无局则 `game` 为 null、列表为 `[]`。非当前 live 的 `interim` 为空。未结束则 `end_ms`、`duration_ms` 为 null。`status`：idle|live|paused|stopped。`channel`：mic|game。段按天、轮、seq、game 在前。

`{"ok":true,"demo":false,"error":"","game":{"id":1,"my_seat":7,"day":1,"round":1,"status":"live","selected_seat":3,"consent":true,"mode":"live","created_ms":1730000000000},"interim":{"mic":"我","game":"他"},"segments":[{"id":10,"day":1,"round":1,"seq":1,"channel":"game","seat":3,"start_ms":1730000000000,"end_ms":1730000004000,"duration_ms":4000,"text":"终稿","note":"手记"}],"games":[{"id":1,"my_seat":7,"day":1,"round":1,"status":"live","demo":false,"created_ms":1730000000000}]}`

动作：`{"request_id":"8b1c","op":"start","game_id":1,"consent":true}`。成功 `{"ok":true,"request_id":"...","game_id":1}`。`new_game` 无 `game_id`。

## 采集
起止用人工 Unix 毫秒。mic 记 `my_seat`，game 只记选中座，共用 `seq`；未选座不送游戏帧。换座、跨天、跨轮、暂停、停止、退出都先 `flush`（先 mic 后 game）。座未变或非 live 只改字段。终稿换行追加并立即提交。字段改完后，仍 live 则重开 mic，有选座再开 game。

同意后才跑 `capture/build/Capture.app/Contents/MacOS/Capture run`（stdin=PIPE），帧进新 `Engine`。模型 `BASE_DIR/.models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01`，缺失或 stderr 写入 `error`。关 stdin 释放，超时 SIGTERM。启动失败不改 status。再起时 live 改 paused，未闭合段补启动时刻，`error` 为「采集已中断，已保留落库文字」。

`start_demo` 不启 Capture。`test_wavs/0.wav`→mic、`1.wav`→game，640 字节一帧，`ts_ms` 从 0 每帧加 20。导出首行含「演示」，按天、轮、seq 列座位、时长、终稿、手记。三表无音频列，字段同 JSON；`actions` 另存 request_id、哈希、状态码、响应。

## blocked
无。
