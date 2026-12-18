# 10 自动选座集成验证

Codex 原生子代理在 `agent/10-validation` 执行。任务指定 `gpt-6.3-astra`、`xhigh`，当前会话未独立回显具体模型 ID 和强度。无返工派发。

新增独立绘制的左右镜像音量条，使用内存 SQLite 和模拟取帧，通过 Django 客户端携带 CSRF 凭证调用开局、预览、校准、逐帧识别、查询、手动选座、复用与关闭接口。逐帧核对座号、待开始状态、同意标记和空记录，确认没有启动采集。README 增加离线自检、实机校准和手动接管步骤。常规安装补齐 NumPy 依赖。旧测试和启动器用例改为核对本机数据库的文件元数据，保留临时库隔离及其余断言。

使用主工作区解释器执行以下命令，27 项全部通过。另在临时目录用两个占位文件复测新建对局与历史查询，确认已有文件不影响测试，改写任一占位文件均能检测到变化。`git diff --cached --check` 通过。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_frames notes.test_speaker notes.test_vision notes.test_vision_flow notes.tests.NotesTest.test_routes_localhost_csrf_and_empty_state notes.tests.NotesTest.test_new_game_validation_idempotency_and_history notes.tests.NotesTest.test_turn_rules_edit_recover_and_schema -v
```

统计限定校准后的 32 帧合成序列。1–12 号依次切换，另含两次中断后的重新确认。应确认的帧命中 14/14，等待确认时留空 14/14，误闪拒识 1/1、多人亮起拒识 2/2、全暗拒识 1/1。预览及手动接管后复用的两帧另行断言。未连接 MuMu、操作游戏、录音、存图或读写真实笔记内容。合成结果不能推算实机表现。启动器与全量回归由主代理另验。
