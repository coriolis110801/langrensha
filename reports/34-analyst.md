# WP34 回执

Codex 原生子代理，gpt-6.3-astra，medium，分支 agent/34-analyst。

新增笔记页「AI 分析」标签，提供独立虚构测试、逐局授权、更新状态、当前本地票型、相对嫌疑排名、摘要、反证、矛盾和投票关系。可展开核对处理后原文。未评分不排名。演示完成后不再轮询，真实局保持串行轮询。关闭、隐藏、离开和切局停止分析并清空，过期响应丢弃。

```sh
NOTES_DB=:memory: /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_analyst notes.test_desk notes.test_insights
git diff --cached --check
```

14 项通过，含 JS 语法、模拟请求与定时器、内存库及模拟网关。测试未联网，未使用真实设备、模型或笔记，未操作 UI。浏览器验收由 Lead 执行。已发送的请求不能撤回。
