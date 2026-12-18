# WP29 MiniMax 入口

Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`，分支 `agent/29-minimax`。返工 0 次。

新增同步 `infer` 和 `MiniMaxError`，固定 SSH 命令和网关模型，非阻塞管道同时收发。使用 60 秒共用时限，按 UTF-8 字节限制输入 256 KiB、响应 1 MiB、正文 128 KiB。严格核对返回字段，只取第一项正文。未接页面或启动后台任务。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -W error::ResourceWarning -m unittest notes.test_minimax -v
git diff --cached --check
```

7 项模拟进程测试通过。覆盖固定参数、提示词隔离、超时清理、离线、错误退出、格式和模型校验、空正文、大小边界与安全提示。初测正文超限用例先碰到响应上限，已将两条边界独立验证。仅使用虚构输入与内存管道，未联网、读取真实数据、调用设备、启动 SSH、改配置或推送。远端连通性与模型实测由 Lead 另验。
