# WP20 天轮、阶段与发言时间

## 接口

- 启用号码识别后，保持原有 `vision op=tick` 调度。另行串行发送 `POST /notes/vision/`，传 `{"op":"inspect","game_id":1,"token":"…"}`，无需 seq。成功通常返回 day、round、phase、warning。期间若切换发言或采集状态，旧画面只返回 warning。以 `state` 为准。失效、并发慢请求或非号码模式返回 409。慢请求在锁外用一张内存图读取阶段和票型，不影响快速取帧。
- `GET /notes/state/` 新增 `game.phase`、`segments[].phase` 和 `timeline[]`，后者每项含 id、day、round、phase、seat、start_ms、end_ms、duration_ms。时间线独立于转写。进行中 end_ms 为空，时长计至最近确认时刻。无局时时间线为空数组。旧局和旧转写段的阶段为 null。
- 手动修正使用 `POST /notes/action/`，例如 `{"op":"set_context","game_id":1,"request_id":"m1","day":3,"round":2,"phase":"day"}`。天轮为正整数，阶段可为 null 或下列值。沿用原有幂等规则，保留选座，挂起自动识别，不回写既有已结束段。

## 更新规则

发言双帧确认后，`election`、`day`、`last_words` 分别代表警上、警下、遗言。当前天数和横幅各自连续两帧一致才生效。旧日画面不倒退天数。换天轮次回 1。「第 N 晚」记 N 和 `night`。新局默认第 1 天，首次确认较大天数时，只校正本次号码会话内新建的临时观察和转写段。

`sheriff_vote` 与 `exile_vote` 分别为警长票和放逐票。裸投票中仅按同日明确的警上或警下上下文消歧，否则保留 `voting`。只有发言、同类投票、同类再发言才进轮。警长票转警下从 1 起，遗言不进轮，`waiting` 保留进轮依据。回看票组本身不改变天轮和阶段。

号码确认时才打开观察，同局最多一条进行中。不录音也可记录，观察本身不生成转写。切换、手动接管、关闭、暂停和换局时收口。异常或超过 5 秒未观测时，按最近确认时刻收口，在下一次状态查询、观察变更或进程重启时落库。live 的座号、天轮或阶段变化共用 hold、flush 和事务内关段及重开段，mic 仍归本人。

## WP21 交接

`timeline.save_ballots(conn, game_id, ballots, context)` 仅在有票组且会话有效时调用。已持动作锁、数据库锁和同一写事务，回调不另开事务、不提交。参数 ballots 为本次 `read_ballots` 的原始元组。context 是字典。

| 字段 | 含义 |
| --- | --- |
| day、round、phase | 当前局上下文，day 初始未确认时为 None，phase 含同日发言消歧，可能沿用上次结果 |
| current_day、current_banner | 仅本次双帧确认的天数、原始横幅，无证据或旧日画面为 None。裸投票中为 voting |
| observed_ms | 本次全图取到时的 Unix 毫秒 |

勿把沿用的阶段当成本帧投票证据。WP21 负责票组归属、持久化、纠错、档案和导出。
