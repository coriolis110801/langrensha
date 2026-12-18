# 08 自动切换发言人

单进程，仅本机 `POST /notes/vision/`。沿用 CSRF cookie 和 `X-CSRFToken`，JSON 必带 `op`、整数 `game_id`。只操作最近新建且未结束的局。idle、paused 可预选，live 和演示可换座。视觉开关独立，绝不启动或恢复音频。

## 页面接口

接口响应均带 `Cache-Control: no-store`。非 POST 返回 405，非本机返回 403。CSRF 验证失败由 Django 在视图前直接返回 403 HTML，页面需先检查状态码。成功含 `ok:true`，失败含 `ok:false,error`。参数错 400，失效、过期、并发或重放 409。凭证只在页面内存中保留。

| op | 另传 | 成功返回及处理 |
|---|---|---|
| number | 无 | 按[发言号码](11-number.md)识别，直接返回新 `token`，替换旧会话。无需预览或校准，首次 tick 才取帧。找不到 Tesseract 时返回 503 和中文提示。 |
| preview | 无 | 点击取一帧，返回 `image`（PNG data URL）、随机 `token`。替换旧会话，最多留一帧，5 分钟单次定时释放。取帧失败 503。 |
| calibrate | token, points, active, size | 按 [07](07-speaker.md) 建 Detector。成功立即释放两端原图，返回新 `token`。参数错可在有效期内重试。 |
| tick | token, seq | 从 1 起逐次加一，每次取一帧，返回 `seq,seat,score,warning`。无结果立即选 null。取帧或识别失败也清空，score 为 null，warning 给中文提示，重置候选。 |
| reuse | token | 用户重新开启同局自动时，凭暂停的会话换新 `token`，重置序号和候选。 |
| disable | token | 作废当前凭证，释放图和模板。保留当前选座。 |

号码识别连续两帧读到同号才选座，`score` 始终为 null。`preview` 和 `calibrate` 仅保留给旧客户端。校准参数为按座号排列的 2–12 个中心坐标 `points:[[x/图宽,y/图高],...]`、唯一亮起的整数座号 `active` 和图标边长占图宽的比例 `size`（0.015–0.10）。

仅用户主动开启后串行 tick，等响应再安排下一次。手动选座（含同座）、暂停、换天轮先停页面调度，服务端挂起识别，旧 token 只可 reuse 或 disable。结束、新局、切到历史或明确关闭时清除会话，页面切局前调用 disable。忽略旧响应，错误停轮询并提示。

成功响应中 `seat` 是整数或 null，`score` 为 0–1 或 null，`warning` 无提示时为空串。手动开始或恢复音频时，已在途的旧帧返回成功，沿用当前座位，`score` 为 null，提示已忽略该帧。同一 token 继续使用下一序号。原有音频同意要求不变。演示结束或自动暂停也会挂起自动切换。

## 归属与并发

在 service 动作锁下预占请求与序号，记下凭证、代次、局、天轮、状态和采集会话。放锁取帧，用独立 Detector 副本识别。交回时及刷新后事务内复核快照，含自动暂停。人工操作和 disable 可抢先失效旧请求。过时帧连候选一起丢弃，复用从初始 Detector 深拷贝。

共用 select 逻辑，同座含双空不写库。live 变座沿用 hold、flush、关段和开段事务，仅内部自动允许清空，mic 仍归本人，game 未选座时不送帧。手动限制不变。

两帧确认有延迟，空档可漏字，遮挡或换布局可能误认。不存画面，无后台取帧。用临时库、模拟取帧与采集验证隔离、过期、重放、抢占和分段。
