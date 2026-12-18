# WP21 投票与玩家档案 mini-RFC

## 归属和去重

- 独立笔记库只增表。正式票按局、天、类型、投票轮次、投票人唯一，保留来源及平票标记。投票轮次独立于发言轮次，超过 1 标为重投。目标 0 仅表示明确弃票。未知不补票。
- `timeline.save_ballots` 在调用方事务内写入。警长票限第 1 天。优先采用票型自身天数。无天数公告仅在本帧双确认的 `current_day` 与已知天数相同、`current_banner` 明确为同类票且没有历史匹配时辅助归属。沿用阶段、裸投票中、发言轮次均不用来补票。
- 待核对按局和规范化票组去重，记录天轮、类型、来源、票对、原因与处理状态。无天数公告的全部票对已被同局同类同轮的**同一组**明确详情包含时，先后顺序均消除重复，不跨组拼接。缺天、缺轮或冲突的记录不计入玩家统计。手工更正优先于详情，详情优先于公告。冲突保留较弱证据待核对，同级不覆盖。已处理项不因重播重新出现。

## 查询与写入

- `state` 增加 `votes[]`（day、kind、round、voter、target、source、tied）、`pending_ballots[]`（id、day、kind、round、votes、source、tied、reason）和 `players[]`（seat、speeches、cast、received）。无局均为空。有局列 12 座，投出和收到仅列正式票。
- `action` 沿用 request_id、game_id、校验、事务及幂等。允许旧局补记。`set_vote` 传 day、kind、round、voter、target，可选 tied。显式 null 清为未知并保护手改。`resolve_ballot` 传 pending_id、decision（accept 或 dismiss），采纳时指定 day、round，已手改的冲突票须单独更正。不同局不能互改。
- 保留旧段和导出原文。按座位、时间列发言天轮、阶段、起止、时长、转写和手记。麦归本人，空麦不计。同座同天轮的重叠观察与转写避免重复，纯观察只列时间。Markdown 追加按人档案和待核对，不重复抄录原文时用段号关联。

临时 SQLite 及模拟输入覆盖升级、回看、两种到达顺序、冲突、更正保护、平票重投、弃票、幂等、本人发言、观察去重与导出。
