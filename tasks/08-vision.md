# 任务：自动切换和笔记联动。先仅写一页以内 mini-RFC 及报告，待批准后实现
- 负责人：Codex 原生子代理
- 分支：agent/08-vision
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
自动切换和笔记联动。先仅写一页以内 mini-RFC 及报告，待批准后实现
## 涉及文件
当前仅 docs/08-vision.md，reports/08-vision.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 单进程。仅本机受 CSRF 保护的 POST /notes/vision/。preview 显式取一帧，返回 data URL 和随机 token，内存限一帧 5 分钟，no-store；calibrate 用 token、points、active、size 建 Detector，成功释放原图，返回新 token；tick 使用校准 token、game_id 及递增序号，每请求一次只读一帧并按结果自动切换；disable 令 token 失效，清理内存；无后台循环。UI 只在用户主动开启后串行 tick。限定最新未结束对局，不能由识别启动/恢复任何音频。复用 service 的 select 和刷新事务，自动可清空 live 座位停止游戏路归属，mic 照旧，手动规则不变。同座不写库。无结果立即清空避免串号，取帧失败也清空提示，失效/过期/并发或重放请求拒绝，手动切换/暂停/结束/换局/换天轮优先，旧帧不得覆盖，不持锁取帧。文档含完整 UI 接口及局限。临时库、mock 测试。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。

## 已批准实施
mini-RFC 通过。允许修改 notes/vision.py、notes/service.py、notes/views.py、notes/urls.py、notes/test_vision.py、docs/08-vision.md、reports/08-vision.md。按 RFC 实现；自动预选后手动开始音频时并发旧帧丢弃，允许 UI 继续 tick。不要变更原有用户同意规则。简洁实现，验证并提交。
