# WP26 首轮设计报告

Codex 原生子代理完成 [mini-RFC](../docs/26-claims.md)，待审核。任务指定 `gpt-6.3-astra / xhigh`，当前会话未提供可独立核验的模型 ID 与强度回执。

- 核对了板名来源、写入幂等、档案和导出接口，列出三类手动说法、版本与撤回、局和板子隔离及提示规则。
- 用 `cat`、`rg`、`sed` 查阅 docs/03、20、21、22、25 与 notes 下的 boards、service、archive、工作台模板。用 `git diff --cached --check` 检查格式，`git diff --cached --name-only` 核对范围。
- 本轮仅提交设计和报告。未实现或运行功能测试，未接触真实笔记、设备、游戏或录音。无设计阻塞。

## 已批准实施

Codex 原生子代理完成后端、测试和[接口示例](../docs/26-claims.md)。沿用原动作幂等，按局和板名追加快照，支持当前和历史对局修订及软撤回，提供档案关联、核对提示与 Markdown 导出。查验按目标座号核对，重复转述同一座不会认定多个魔镜少女。任务指定 `gpt-6.3-astra / xhigh`，运行环境未提供独立模型回执。

- 运行 `NOTES_DB=:memory: /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_claims notes.test_archive notes.test_boards`，新增 5 项、回归 16 项，全部通过。覆盖错误输入、原子回滚、重复请求、跨局跨板、修订冲突、历史保留、档案关联、两板提示和导出。
- 用 `git diff --cached --check` 与 `git diff --cached --name-only` 检查格式与范围。未操作设备、游戏或真实笔记。前端表单切局失效和请求响应时序由后续工作台接入验证。本包无阻塞。
