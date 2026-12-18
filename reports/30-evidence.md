# WP30 本局证据快照

执行者为 Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`，分支 `agent/30-evidence`。

新增纯函数、离线测试和接口说明。读取指定本局的有效结构化记录和闭合转写，按字段筛选、掩码、稳定排序并限制 UTF-8 紧凑 JSON 大小。未读取真实数据、操作设备、联网或调用模型。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_evidence notes.test_archive notes.test_claims notes.test_boards
git diff --cached --check
```

28 项测试通过，含 7 项快照测试。使用虚构数据和内存库验证编辑、撤回、跨局过滤、稳定引用、隐私字段及大批量中英文和控制符输入。掩码仅覆盖常见格式，不能保证识别所有口述隐私。超限时可能省略旧证据，调用方须关注 truncated。无阻塞。
