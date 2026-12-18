# 12 接入号码选座

Codex 原生子代理在 `agent/12-link` 完成，返工派发 0 次。任务指定 `gpt-6.3-astra`、`xhigh`，会话未独立回显实际模型 ID 和强度。

`POST /notes/vision/` 新增 `number`。检查对局和 Tesseract 后直接启用 NumberDetector，复用既有凭证、分段、暂停和人工接管机制。保留旧校准接口，未改数据库和前端。缺少程序时返回 503；识别失败时清空座位并给中文提示。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_vision notes.test_number notes.test_vision_flow -v
git diff --cached --check
```

18 项测试通过，覆盖首次开启无预览、两帧确认、空分数、依赖缺失、采集同意、失败清空、手动抢先、旧请求失效、复用及关闭。仅用临时库、合成图、模拟 OCR 与模拟采集，未验证真机准确率。无阻塞。
