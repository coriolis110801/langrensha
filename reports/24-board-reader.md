# WP24 右上角板名识别

Codex 原生子代理，分支 `agent/24-board-reader`。派发指定 `gpt-6.3-astra`、`xhigh`，运行时未提供可独立核对的具体模型 ID。返工 0 次。

新增 `notes/board_reader.py`、`notes/test_board_reader.py` 和接口文档。单帧仅裁右上板名，完整匹配目标名称或已知其他名称，其余返回空值。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_board_reader -v
git diff --cached --check
```

5 项合成测试通过，覆盖裁片、整行匹配、同一行拆字、其他板名、噪声与 OCR 失败。未操作设备、录音、保存画面、写真实笔记或推送。未知板名保守返回空值。本机 OCR、接入和连续两帧确认交由主代理处理。
