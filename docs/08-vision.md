# 08 自动切换发言人 mini-RFC

单进程，仅本机 `POST /notes/vision/`。沿用 CSRF cookie 和 `X-CSRFToken`，JSON 必带 `op`、整数 `game_id`。只操作最近新建且未结束的局。idle、paused 可预选，live 和演示可换座。视觉开关独立，绝不启动或恢复音频。

## 页面接口

所有响应 `Cache-Control: no-store`。成功含 `ok:true`，失败含 `ok:false,error`。参数错 400，失效、过期、并发或重放 409。页面只在内存持有图和凭证。

| op | 另传 | 成功返回及处理 |
|---|---|---|
| preview | 无 | 点击取一帧，返回 `image`（PNG data URL）、随机 `token`。替换旧会话，最多留一帧，5 分钟单次定时释放。取帧失败 503。 |
| calibrate | token, points, active, size | 按 [07](07-speaker.md) 建 Detector。成功立即释放两端原图，返回新 `token`。参数错可在有效期内重试。 |
| tick | token, seq | 从 1 起逐次加一，每次取一帧，返回 `seq,seat,score,warning`。无结果立即选 null。取帧失败也清空，score 为 null，warning 给中文提示，重置候选。 |
| reuse | token | 用户重新开启同局自动时，凭暂停的校准换新 `token`，重置序号和候选。 |
| disable | token | 作废当前凭证，释放图和模板。保留当前选座。 |

仅用户主动开启后串行 tick，等响应再安排下一次。手动选座（含同座）、暂停、换天轮先停页面调度，服务端挂起校准，旧 token 只可 reuse 或 disable。结束、新局、切到历史或明确关闭时清除校准，页面切局前调用 disable。忽略旧响应，错误停轮询并提示。

## 归属与并发

在 service 动作锁下预占请求与序号，记下凭证、代次、局、天轮、状态和采集会话。放锁取帧，用独立 Detector 副本识别。交回时及刷新后事务内复核快照，含自动暂停。人工操作和 disable 可抢先失效旧请求。过时帧连候选一起丢弃，复用从初始 Detector 深拷贝。

共用 select 逻辑，同座含双空不写库。live 变座沿用 hold、flush、关段和开段事务，仅内部自动允许清空，mic 仍归本人，game 未选座时不送帧。手动限制不变。

两帧确认有延迟，空档可漏字，遮挡或换布局可能误认，需重新校准。不存画面，无后台取帧。用临时库、模拟取帧与采集验证隔离、过期、重放、抢占和分段。
