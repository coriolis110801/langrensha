# 16 加速号码识别

Codex 原生子代理在 `agent/16-fast-tick` 实施，返工 0 次。任务指定 `gpt-6.3-astra`、`xhigh`，当前会话只标明 Codex 基于 GPT-6，无法独立核验具体模型 ID 和推理强度。

号码识别接入 `capture_number_frame()`，旧预览和校准仍用完整帧。识别阈值不变，每帧独立读取，超过 1.5 秒重新累计两次同号。页面串行请求，每次从本次开始补足 250 毫秒，警告后等 1 秒。座位变化触发状态刷新，定时刷新复用在途请求，凭当前会话和请求序号丢弃过时响应。写入队列及录音同意逻辑未改。

```sh
NOTES_DB=:memory: /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_frames notes.test_number notes.test_number_flow notes.test_vision -q
sed -n '/^  <script>$/,/^  <\/script>$/p' notes/templates/notes/index.html | sed '1d;$d' | node --check
git diff --cached --check
```

36 项测试、页面语法及差异检查通过。两种取帧入口分别模拟，合成窄图用本机 Tesseract 验证。另以同一解释器拦截 `frames._run`，运行号码、视觉及各自流程测试共 27 项，通过且底层设备命令调用 0 次。

用 `node` 的 `vm` 在内存执行完整页面脚本，模拟 DOM、请求和时钟。90 毫秒请求补 160 毫秒，400 毫秒请求后延时为零，拖延 3.1 秒后只发一帧。错误退避、同座慢刷新、响应乱序、连续手动选座、复用和关闭后忽略旧响应均通过。

未接设备、操作游戏、录音、存图或写真实笔记。250 毫秒是调度目标，实际耗时受取帧、OCR 和浏览器调度影响，本包未测实机速度。
