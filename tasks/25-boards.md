# 任务：两套配置、规则和板名双帧接入
- 负责人：Codex 原生子代理
- 分支：agent/25-boards
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
两套配置、规则和板名双帧接入
## 涉及文件
notes/boards.py、notes/vision.py、notes/service.py、notes/db.py、notes/test_boards.py、docs/25-boards.md，reports/25-boards.md。只改列出的文件。先读相关代码、docs/20-timeline.md 及相关接口文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 在 notes/boards.py 集中配置，按用户提供的 12 人规则。镜隐迷踪：平民4、魔镜少女/女巫/猎人/守卫各1、普通狼人3、觉醒隐狼1。魔镜少女查具体身份，验出神民仍可能是模仿后的觉醒隐狼，不能直接认好。奇迹商人：平民4、预言家/女巫/守卫/奇迹商人各1、普通狼人3、狼王1。无猎人，商人整局可给一人一次查验/毒药/守护，幸运儿可留技能；自称互证不等于坐实身份。仅供用户笔记提示，别推断隐藏身份。
用独立按 game_id 的表向后兼容旧库，保持默认未确认。复用 vision._inspect 慢通道完整帧，连续两次相同明确板名才自动记录，空白打断，unsupported 单独展示；板名稳定后避免每帧 OCR。手动 set_board 可选两中文名或 null 恢复自动，手动高优先，不让旧观察覆盖。历史不跨局，不改阶段、选座、票型或录音。沿用 service.handle + _save 幂等。state 顶层 board 对象含 name、source、roles、tips，未开局也安全；导出标板名。为WP26预留 boards.get(conn,gid) 返回上述结构；只记板子不存图。临时库单测，文档写清接口。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
