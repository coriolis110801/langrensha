# WP25 对局板名和规则提示

由 Codex 原生子代理完成。任务指定 gpt-6.3-astra / xhigh，运行环境未另行提供模型版本或强度回执。

- 新增按局保存的 game_boards 表、两套 12 人配置和规则提示。状态、历史查询、导出和手动更正共用同一份配置。
- 复用 inspect 的内存完整帧和写入事务。连续两帧一致才记录，手改或重置丢弃旧读数，确认后跳过板名 OCR。未改 tick。
- 仅使用内存库和模拟帧。以下 34 项测试通过，覆盖空库、旧库、局间隔离、空白中断、手动优先、重放与冲突、在途重置及时间线和票型回归。

```sh
NOTES_DB=:memory: '/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python' -B -m unittest notes.test_boards notes.test_board_reader notes.test_timeline notes.test_archive
git diff --cached --check
```

未操作设备、游戏或真实笔记，未做实机识别。上游将明确的其他板名统一标为 unsupported，无法区分具体名称。接口见 docs/25-boards.md。
