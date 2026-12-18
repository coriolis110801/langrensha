# 06-frames 取帧报告

Codex 原生子代理，分支 `agent/06-frames`。任务指定 `gpt-6.3-astra`、`xhigh`，本会话未独立回显模型 ID。

新增 `notes.frames.capture_frame()`、`FrameError`、单元测试和接口说明，补充 Pillow 依赖。限定 MuMu 自带工具、唯一运行实例和本机连接。截图前后检查焦点，在内存中校验竖屏 PNG 并转为 RGB。

运行 `/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_frames -v`，7 项通过。另用同一解释器从空数据到仅缺最后一个字节逐一测试合成 PNG 的 78 种截断，全部拒绝。`git diff --cached --check` 通过。

测试模拟所有外部命令，未连接真实设备、录音、操作游戏、存图或读写真实笔记。未在真机验证。窗口焦点检查的局限见 `docs/06-frames.md`。
