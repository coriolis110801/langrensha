# WP28 两板离线验收

Codex 原生子代理执行，任务指定模型为 `gpt-6.3-astra`，推理强度为 `xhigh`。运行环境未单独提供实际模型标识。

新增 `notes/test_board_flow.py`，补充 README 的操作步骤和识别边界。Django Client 开启 CSRF 校验，使用内存 SQLite、模拟帧与合成 OCR 文字框。测试断言未调用音频采集入口。

```bash
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_board_flow -v
```

2 项通过。镜隐查验更正后更新玩家关联并保留旧版，新局奇迹赠送关联商人、幸运儿和目标，旧局导出不变。未支持板拒绝录入的 409 符合预期。手动修正可录入，恢复自动后重新双帧确认并隔离旧板说法。

未操作浏览器或游戏，未连接真实设备或真实笔记库。合成输入无法衡量实战 OCR 准确率。全量回归和实机观战由主代理另行记录。
