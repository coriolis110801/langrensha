# WP43 实时战况执行报告

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/43-situation`。设计说明提交 `000d903`，审核通过后实现。

- 一键开局后，在临时转写下方显示实时战况。可直接看到局势摘要、关系、座号观点、身份和报验、站边、认好、怀疑、变化、言票差异和追问。各行可展开查看带来源的原文。新证据等待期间显示上版时间，修正或撤回后清除失效结果。
- 复用已有脱敏快照、票型提示、轮询和同一次 M4 请求。只扩展输出，保留旧格式。依据本人引用归并质疑和互保，唯一身份对跳需板子支持。实票内容由记录生成。对不上天、轮次或票种的发言不列言票差异。开发中按复查建议增加错轮、错票种和异常扩展字段测试。
- 52 项测试通过。使用虚构转写、模拟网关、内存库和 Node 页面替身，覆盖复核等待、自动更新、引用、证据更正、撤回、会话隔离和关闭。执行命令如下。

```sh
NOTES_DB=:memory: /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_situation notes.test_deduce notes.test_patterns notes.test_evidence notes.test_insights notes.test_analysis_flow notes.test_analyst notes.test_quickstart notes.test_review
git diff --check
```

未访问真实设备、对局或外部服务，未切换服务，未推送。模型摘要、站边等语义仍需结合原文判断。证据稀少、板子未知、轮次不明或旧版模型回复时，相关栏目可少写或留空。实际模型生成质量和耗时未实测。
