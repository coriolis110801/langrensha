# 任务：03-notes
- 负责人：cursor
- 分支：agent/03-notes
- 模型：grok-4.7-xhigh
- 推理强度：xhigh
- 选择理由：存量数据与幂等
## 目标及验收标准
必读 docs/01-capture.md docs/02-asr.md werewolf_game/urls.py。先写一页接口 mini-RFC，不研究其他方案。Django 增加 /notes/ 渲染 notes/index.html（模板交 WP04），GET /notes/state/ 返回 JSON（可轮询，支持按局取历史），POST /notes/action/ 接 JSON 有 CSRF，GET /notes/export/ 下载 Markdown。仅 localhost。独立 SQLite 默认 BASE_DIR/.notes/history.sqlite3（测试可用环境变量改路径），不得碰原数据和表。单进程 runserver --noreload，多线程锁串行。新建局输入我的座位1-12，玩家切换/暂停恢复/下一天/下一轮/停止、改已结束发言座位文字和手记、历史查阅，写操作 request_id 幂等。每轮人工点选游戏发言座位形成发言时段，记录天/轮/顺序/起止时长。麦克风单列为我并按我的座位检索，游戏路归到当前选中玩家，不混写，未选择不采集。时间段以人工切换为准，切换先flush，暂停/停止/退出释放。每次明确开始且确认参与者同意才启动 capture/build/Capture.app/Contents/MacOS/Capture run (stdin=PIPE)，接 asr.engine.Engine，模型默认 .models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01。展示两路临时文本，终稿及时落库，崩溃恢复已存文字，有可见错误。另有无需真实录音的演示入口用模型 test_wavs/0.wav 1.wav 模拟双路经过真实 Engine，标明演示。无音频留存，不改系统设置。测试用 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。设计限一页，写清给 WP04 的 JSON 示例字段，直接提交。
## 涉及文件
当前仅写不超过一页的 docs/03-notes.md mini-RFC 和 reports/03-notes.md，禁止实现。审核通过后实现范围为 notes/、werewolf_game/urls.py、docs/03-notes.md（不含界面模板），以及 reports/03-notes.md，其他文件不可改。
## 完成后
报告写入 reports/03-notes.md，列改动、验证、遗留问题、命令和模型 ID。模糊处标 blocked。只提交允许文件，任务文件由 Lead 管理。禁止 push、删分支、改密钥/.env、操作真实数据库、启用真实录音或改系统设置。无需再派发。中文，简洁。

## Lead 审核
mini-RFC 通过。现在执行实现和自测，按上述实现范围修改，更新报告并提交。不要重复前期调研，精简实现，集中批量写文件和验证，不等其他人。
补充：必须先有选座才可启动或恢复，暂停保留座位，下一轮/天暂停清空选座。demo 可在 paused 重启，默认选非本人座位。未选座不采集。空 mic 不作独立轮次，状态标明 channel。用 NOTES_MODEL_DIR 可指向主仓库 .models 下模型测试。stderr 正常诊断不要作为错误展示。支持前端停止时迅速释放，状态查询兼作心跳，真实采集无人轮询超60秒自动暂停，启动进程 stdin=PIPE。保持文档接口同步。尽量简洁实现，重点跑临时库测试。勿重复研究。
