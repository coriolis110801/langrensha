# WP20 天轮、阶段与发言时间 mini-RFC

## 数据与接口

SQLite 幂等补充 `games.phase` 和 `segments.phase`，旧记录留空。独立观察表按局、天、轮、阶段、座号记录起始、最近确认和结束毫秒，每局最多一条进行中。仅号码双帧确认启动观察，未录音也计时，不生成转写段。切换、识别中断、手动接管、关闭、换局或暂停时收口。异常退出或超时以最近确认时刻截断，进程重启也修复。

`state` 增加 `game.phase`、`segments[].phase` 和 `timeline[]`，后者含 id、day、round、phase、seat、start_ms、end_ms、duration_ms。新增幂等 `action op=set_context`，传 game_id、request_id、day、round、phase，允许人工更正天轮，暂停自动识别。保留原选座、换天和换轮操作。

## 快慢通道

`tick` 继续按序号取窄帧，使用 `confirmed_kind`。仅启用号码模式时允许 `vision op=inspect(game_id, token)`，独立单飞，锁外取一张全图读阶段和票型，随后释放。提交前复核局、凭证、采集状态和期间的阶段变更，不让旧慢帧覆盖新发言。

当前天数、横幅分别连续两次一致才采信。天数仅前进，换天轮次回 1。「第 N 晚」为第 N 天的 `night`，不设为白天。裸投票只按同日明确的警上或警下发言推断，其他保留 `voting`。同日发言经投票后再有警上或警下发言只进一轮，遗言不触发。历史票永不驱动当前状态。

## 事务与交接

复用现有动作锁和选座事务。座号、天轮或阶段变化时，live 先 hold 并在数据库锁外 flush，事务中再校验、切段、写观察和更新对局。慢帧同事务调用 `timeline.save_ballots(conn, game_id, ballots, context)`，传原始票组、确证的当前天轮阶段和观测时间。WP21 实现持久化、纠错、档案与导出。本包只保留空回调。

用临时库及模拟帧覆盖旧库升级、慢帧竞争、双帧与进轮、断线恢复、会话切换、人工优先和 live 切段。
