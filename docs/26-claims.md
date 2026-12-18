# WP26 板子笔记与说法核对

只记录手动填写的玩家说法，全部待验证。当前局和历史局共用同一接口。仅当 [board](25-boards.md) 的 source 为 auto 或 manual 且板名受支持时启用。转写内容不参与核对。

## 写入和修订

`POST /notes/action/` 沿用 [鉴权、幂等和成功响应](03-notes.md)。新增和修正提交完整 claim，撤回只传版本标识。每次新操作换 request_id，重试保留原请求。表单打开时固定 game_id、board、id 和 rev，切局换板立即作废，提交前复核，旧响应不更新新视图。成功后刷新 state 读取最新 id 和 rev。

```json
{"op":"add_claim","request_id":"c1","game_id":1,"board":"镜隐迷踪","claim":{"kind":"mirror","speaker":3,"night":1,"target":6,"role":"女巫","note":"警上报验"}}
{"op":"edit_claim","request_id":"c2","game_id":1,"board":"镜隐迷踪","id":1,"rev":1,"claim":{"kind":"mirror","speaker":3,"night":1,"target":7,"role":"女巫"}}
{"op":"withdraw_claim","request_id":"c3","game_id":1,"board":"镜隐迷踪","id":1,"rev":2}
{"op":"add_claim","request_id":"c4","game_id":2,"board":"奇迹商人","claim":{"kind":"role","speaker":2,"role":"猎人"}}
{"op":"add_claim","request_id":"c5","game_id":2,"board":"奇迹商人","claim":{"kind":"gift","speaker":1,"merchant":1,"lucky":8,"night":2,"skill":"查验","usage":"未透露"}}
{"op":"add_claim","request_id":"c6","game_id":2,"board":"奇迹商人","claim":{"kind":"gift","speaker":8,"merchant":1,"lucky":8,"night":2,"skill":"查验","usage":"已用","use_night":3,"target":12,"result":"狼人"}}
```

同一写事务按局重读板名，按局、板名、记录号查版本。无局或无对应记录返回 404，板名不符、禁用、版本过期或已撤回返回 409，字段错误返回 400。独立笔记库按 `(game_id, board, id, rev)` 唯一追加快照，编号跨局唯一，版本从 1 递增。撤回复制末版并标记。换板隐藏原记录，切回可查。

## claim 字段

共用 `speaker`（报告者）、`kind`、可选字符串 `note`。座号限整数 1–12，夜序限正整数至 2147483647，均拒绝布尔值。可选项没填就省略，不能传 null 或额外字段。

| kind | 内容和限制 |
| --- | --- |
| role | 两板均可自称 `role`，从 `board.roles` 的键中选，奇迹商人另允许猎人并提示本板无猎人。 |
| mirror | 仅镜隐迷踪，`night, target, role` 记查验夜、目标及本板具体身份。 |
| gift | 仅奇迹商人，`merchant, lucky, night, skill, usage` 记商人、幸运儿、赠送夜、查验／毒药／守护、已用／未用／未透露。商人和幸运儿须不同座，报告者为双方之一。已用可补 `use_night`（不早于赠送夜）、`target`，已用查验可补 `result`（好人／狼人）。 |

## 查阅与提示

`GET /notes/state/?game_id=…` 返回本局本板 `claims` 和 `warnings`，无局或禁用时均为空数组。以下为两条自称的示意。

```json
{"claims":[{"game_id":1,"board":"镜隐迷踪","id":1,"rev":1,"created_ms":1000,"changed_ms":1000,"withdrawn":false,"claim":{"kind":"role","speaker":2,"role":"女巫"},"history":[]},{"game_id":1,"board":"镜隐迷踪","id":2,"rev":1,"created_ms":1200,"changed_ms":1200,"withdrawn":false,"claim":{"kind":"role","speaker":4,"role":"女巫"},"history":[]}],"warnings":[{"message":"女巫只有一名，请核对涉及2号、4号的说法。查验还需考虑觉醒隐狼模仿的可能。","claim_ids":[1,2]}]}
```

按首次记录的 Unix 毫秒和 id 排序，每项含末版及 `history`。旧快照按版本升序，不含末版和嵌套 history。每版保留 created_ms，另记 changed_ms 和 withdrawn。仅有效末版参与提示和 [玩家档案](21-archive.md) 的 `players[].claim_ids`，按报告者、目标、商人、幸运儿去重关联。无有效说法时省略该字段，前端按空数组读取。Markdown 导出另列修订与撤回历史。

按配置核对自称身份和查验目标涉及的唯一角色。多人重复报同一座不冲突，报告者不会自动记作魔镜少女。请保留 `board.tips`，验出好人身份仍可能是模仿后的觉醒隐狼。奇迹商人整局只能赠送一次，商人、幸运儿、赠送夜或技能不一致时提示核对。同一赠送只比较已披露的使用细节。相互印证也不确认身份。
