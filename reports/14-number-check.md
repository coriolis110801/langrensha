# 14 发言号码集成验证

Codex 原生子代理在 `agent/14-number-check` 完成，返工派发 0 次。任务指定 `gpt-6.3-astra`、`xhigh`，运行环境未单独回显实际模型 ID 和推理强度。

README 改为号码直读，补充安装、自检、适用画面、手动接管和录音独立控制。新增页面接口测试，使用内存 SQLite、Django CSRF 校验、合成画面和本机 Tesseract。缺少程序或英文语言包时跳过这组测试。

```sh
tesseract --list-langs
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_number_flow -v
git diff --cached --check
```

已确认有 eng。3 项测试通过。普通和警上发言各验证 11→10→9、无发言清空和重新确认。手动抢先时旧帧不能覆盖座位，继续时重新确认，关闭后保留选座并拒绝旧请求。4 次 409 为预期结果。全程待开始、未经录音同意、无发言记录，音频入口未调用。

未连接设备、操作游戏、录音、保存画面或写真实笔记。合成结果不能推算实机表现，其他前缀未覆盖。全量回归和实机核对由主代理执行。
