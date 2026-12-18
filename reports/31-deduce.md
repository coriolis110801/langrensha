# WP31 本局推理请求与校验

Codex 原生子代理，模型 `gpt-6.3-astra`，强度 `xhigh`，分支 `agent/31-deduce`。返工 0 次。

新增 `notes/deduce.py`、`notes/test_deduce.py` 和接口说明。固定中文短输出要求，转写和本地提示按 JSON 数据传入。只接受已有证据直接关联的座号，校验得分、引用、文本、重复和额外字段，拒绝正文以外的思考内容。无排名或模型调用。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_deduce -v
git diff --cached --check
```

7 组测试通过。覆盖伪造指令与引文、声明和票的座号归属、空证据、重复项、代码围栏、非法 JSON、分数和长度边界。只用虚构输入，未联网、读真实笔记、操作设备或推送。语义是否准确及 60 秒内能否完成须另行实测，结构校验无法保证。
