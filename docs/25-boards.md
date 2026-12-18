# 对局板名和规则提示

`GET /notes/state/` 顶层的 `board` 与 `notes.boards.get(conn, gid)` 返回相同结构。读取历史局使用对应的 `game_id`。未开局、旧局没有记录、尚未确认或手动恢复自动时，返回以下默认值。

```json
{"name":null,"source":"unknown","roles":{},"tips":[]}
```

| source | name | 含义 |
| --- | --- | --- |
| unknown | null | 未确认 |
| auto | 镜隐迷踪或奇迹商人 | 两次连续识别一致 |
| manual | 镜隐迷踪或奇迹商人 | 手动指定 |
| unsupported | null | 连续两次收到已知其他板子的标记，显示“暂不支持” |

`roles` 是角色名到人数的映射（含“普通狼人”），`tips` 为笔记提示字符串数组。未确认和暂不支持时两者均为空。规则集中在 `notes/boards.py`，只提示公开配置和查验、技能的局限，不判断玩家身份。Markdown 导出包含板名或未确认、暂不支持状态。

## 手动选择

向 `POST /notes/action/` 提交下列请求。使用原有 CSRF 和幂等规则，历史局也可更正。

```json
{"op":"set_board","game_id":1,"request_id":"board-1","name":"镜隐迷踪"}
```

`name` 必填，也可传 `"奇迹商人"` 或显式 `null`。传 null 会清除本局记录，等待号码识别下两次连续一致的新读数。每次新操作换一个 request_id。手改期间不会自动覆盖。

## 自动确认

复用 [inspect](20-timeline.md) 已取到的完整帧，在锁外调用 [read_board](24-board-reader.md)。空白、读取失败、过期帧打断确认。读板器将已知其他板子统一返回为 `unsupported`，无法区分其具体名称。确认后停止本局板名 OCR，阶段和票型仍正常读取。切换识别会话会丢弃未确认的候选，手改或重置同时作废在途板名。快通道 tick 不读板名。

`game_boards` 以 game_id 为主键，只存已确认的板名和来源。随笔记库初始化建表，旧局无需补录。调用方持有数据库锁，自动记录随本次 inspect 的回调一并提交。无需额外截图，不保存图像。
