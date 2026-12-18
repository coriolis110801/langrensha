# WP20 天轮、阶段与发言时间

执行者为 Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`。本次只提交 `docs/20-timeline.md` 方案和报告，待审核后实现。

已用 `cat` 阅读任务、docs/03、08、18、19 及 notes/vision.py、service.py、db.py、views.py，用 `rg` 检查采集结束与数据库锁位置。执行 `git diff --cached --check` 核对文档。未改代码、执行真实采集或访问真实笔记。当前无外部阻塞。

## 实现与复核

Lead 批准后按审核意见实施。警长、放逐分别进轮，初次确认天数只校正当前识别会话新增的行。补充 `current_day`、`current_banner` 将当前帧证据和沿用的上下文分开。返工 0 次。

- 补充幂等 SQLite 迁移、独立发言观察、时间线查询、手动 `set_context` 和转写阶段。快慢通道共用事务提交，慢通道另设单飞锁，OCR 不占动作锁。新增第 N 晚识别。
- 用 `./ocr/build.sh` 构建本机 OCR。执行 `/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest discover -s notes -t . -v`，88 项中 85 项通过、3 项跳过，原因分别为工作树缺少样音、缺少语音模型、18766 端口已占用。新增 13 项全过。首轮发现空 state 精确断言缺少新增 timeline 字段，已补充并重跑。
- 核验模拟并发、手动优先、迟到天数、同号切阶段、旧库、跨局、断线、live 刷新失败、旧票回看、票组回调事务回滚和可靠上下文。用 `git diff --cached --check` 检查变更。

仅使用模拟帧和临时数据库。未采集真实数据、操作游戏、保存画面、录音或推送。异常离开后按最近确认时刻截断，超过 5 秒时在下一次查询、观察变更或重启时收口。前端轮询与 WP21 票组持久化另行接入。
