# 投票与玩家档案

## 归属与校对

独立笔记库新增 `votes`、`vote_rounds`、`ballot_checks`。现有局无需重建。识别由 `timeline.save_ballots(conn, game_id, ballots, context)` 写入 [WP20 同一事务](20-timeline.md)。正式票按局、天、类型、投票轮次、投票人唯一。警长票限第 1 天。投票轮次与发言轮次分开，超过 1 为重投。目标 0 仅表示明确弃票。

优先采用票型自身天数。无天数公告只有本帧双确认的 `current_day` 与已知天数相同、`current_banner` 明确为同类票才可能补天。先前已在别日看到或与别日正式票部分重合时保留待核对。无天数公告的全部票对被同局同日同类同轮的一组明确票覆盖时，先后顺序均消除重复，不跨组拼接。后到的完整详情可以纠正以横幅临时辅助的归属。

缺天或缺轮保留待核对。手改优先于明确详情，详情优先于公告。同一人同组投向不同目标时保留较强来源，同级保留先到记录，另一种投向进入待核对。相同目标直接合并。采纳、忽略或已完全覆盖的同一条记录不会随画面重播重新出现。

## 状态

`GET /notes/state/?game_id=1` 保留原字段，另有三个数组。无局时均为空，有局时 `players` 依序列出 1–12 座。

| 数组 | 每项字段 |
| --- | --- |
| `votes` | `day`、`round` 正整数，`kind` 为 `sheriff_vote` 或 `exile_vote`，`voter` 整数 1–12，`target` 整数 0–12，`source` 为 `overview`、`announcement` 或 `manual`，`tied` 为本轮平票布尔值 |
| `pending_ballots` | `id` 正整数，`day`、`round` 为正整数或 null，`kind`、`source`、`tied` 同上，`reason` 字符串，`votes` 为 `[[投票人, 目标], ...]`，如 `[[1,3],[2,0]]` |
| `players` | `seat` 整数 1–12，`cast`、`received` 各为正式票对象数组，`speeches` 为发言对象数组，按开始时间排序。弃票仅列在投出方。未知票和待核对不计入正式票 |

`speeches` 与 `segments` 的字段一致。每项包含整数 id、seat、day、round、start_ms，整数或 null 的 seq、end_ms、duration_ms，字符串或 null 的 phase，字符串 channel、text、note。channel 取 game、mic 或 observation。仅观察时 seq 为 null，text 和 note 为空字符串，id 指向 timeline，前端应按 channel 区分记录来源，只允许编辑已结束的音频段。重叠的同座同天轮同阶段观察不重复计入。麦克风段归本人，转写和手记都为空才忽略。无法确认座位的旧段保留在原列表。

## 手工操作

`POST /notes/action/` 沿用原有鉴权、校验、幂等和响应，允许更正已结束的旧局。以下为独立请求示例。

```json
{"op":"set_vote","request_id":"v1","game_id":1,"day":2,"kind":"exile_vote","round":1,"voter":4,"target":7,"tied":true}
```

仅 tied 可省略。指定时更新整轮的平票标记。target 传 0 表示弃票，显式 null 表示清为未知并保护手改。

```json
{"op":"resolve_ballot","request_id":"v2","game_id":1,"pending_id":8,"decision":"accept","day":2,"round":1}
```

采纳须指定 day 和 round，按手工确认保存。同组有手改冲突时整次拒绝，须先单独更正。decision 传 `dismiss` 时忽略该项，无需天轮。已处理或不属于本局的待核对 id 返回 404。

Markdown 保留原始转写与手记，档案按人附发言阶段、起止、时长、原文链接、投出和收到的票，另列待核对。起止按系统 `/etc/localtime` 换算，并标注 UTC 偏移。无法读取系统时区时使用 UTC。
