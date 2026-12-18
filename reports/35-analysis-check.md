# WP35 分析联调与说明

Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`，分支 `agent/35-analysis-check`。

新增两项 Django 客户端离线联调，覆盖授权、虚构转写和板子说法、投票、更正与撤回、增量刷新、隐私、引用核对、会话失效和错误模型路由。更新 README 和验收说明。未使用真实笔记、设备、网络或模型服务。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_minimax notes.test_evidence notes.test_deduce notes.test_patterns notes.test_insights notes.test_analyst notes.test_analysis_flow
git diff --cached --check
```

43 项离线测试全部通过，Node.js v22.23.2。Lead 单独反馈虚构样例实调有一次 57.25 秒成功、另一次约 122 秒网关失败，已在验收文档注明。180 秒为本地上限，无法保证延迟和准确率。无阻塞。
