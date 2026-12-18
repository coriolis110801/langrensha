# 19-ballots

执行者为 Codex 原生子代理，模型 ID 为 `gpt-6.3-astra`，推理强度为 `xhigh`。分支为 `agent/19-ballots`。

完成票型一览及紧凑公告的单帧识别、只含数字笔画的模板、接口说明和合成图测试。未接入数据库、取帧或发言识别循环。未操作游戏或保存游戏画面。

在本工作区执行以下命令，30 项测试均通过，其中票型测试 9 项。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_ballots notes.test_phases notes.test_number
git diff --cached --check
```

另在内存中用 PIL 默认字体逐个合成 1–12 号圆圈并用本机 Tesseract 读取，12 个均正确。Lead 在调参阶段反馈本局 4 页详情的 29 票和 2 条公告的 8 票与画面一致，只验证了这一局。平票、重投、弃票和其他局的界面仍需更多样本验证。缺字会漏票，不据此认定弃票。首部截断的放逐公告可能没有明确天数，返回 `None`。目前无阻塞。
