# 08 自动切换首轮报告

Codex 原生子代理，分支 `agent/08-vision`。任务指定 `gpt-6.3-astra`、`xhigh`，本会话未独立回显具体模型 ID。

仅提交 `docs/08-vision.md` 和本报告。方案允许 idle、paused、live 和演示独立识别，定义同局复用、人工优先与空座时的分段处理。无蓝图阻塞，待审核后实施。

使用 `cat docs/*.md`、`cat notes/service.py notes/views.py notes/urls.py notes/speaker.py`、`cat notes/capture.py notes/db.py` 和 `rg` 核对接口、状态、锁与页面调用，执行 `git diff --cached --check`。本轮只写文档，未跑实现测试，未录音、操作游戏、存图或写真实笔记。
