# 08 自动切换首轮报告

Codex 原生子代理，分支 `agent/08-vision`。任务指定 `gpt-6.3-astra`、`xhigh`，本会话未独立回显具体模型 ID。

仅提交 `docs/08-vision.md` 和本报告。方案允许 idle、paused、live 和演示独立识别，定义同局复用、人工优先与空座时的分段处理。无蓝图阻塞，待审核后实施。

使用 `cat docs/*.md`、`cat notes/service.py notes/views.py notes/urls.py notes/speaker.py`、`cat notes/capture.py notes/db.py` 和 `rg` 核对接口、状态、锁与页面调用，执行 `git diff --cached --check`。本轮只写文档，未跑实现测试，未录音、操作游戏、存图或写真实笔记。

## 获批后实施

Codex 原生子代理，分支和模型信息同上。完成本机 CSRF 保护的预览、校准、逐帧切换、同局复用和关闭接口，复用原有选座事务。人工优先，启动音频时丢弃在途旧帧，后续序号可继续。音频同意和手动清空限制保持原样。文档列明页面接入方式。

使用主工作区虚拟环境运行以下命令，26 项通过。首轮模拟关闭时误将上一轮的座位视为当前值，已按第一帧未确认时清空座位的规则修正测试。另执行 `git diff --cached --check`。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_vision notes.test_speaker notes.test_frames notes.tests.NotesTest.test_routes_localhost_csrf_and_empty_state notes.tests.NotesTest.test_new_game_validation_idempotency_and_history notes.tests.NotesTest.test_turn_rules_edit_recover_and_schema
```

只用临时库、模拟采集和内存合成画面。未读取真实设备或实际笔记库，未验证真实识别率。页面接入另包完成。视图响应禁缓存，CSRF 失败由 Django 中间件直接返回默认 403 页面。无阻塞。
