# 任务：加速号码识别轮询，保留防误判和手动优先
- 负责人：Codex 原生子代理
- 分支：agent/16-fast-tick
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
加速号码识别轮询，保留防误判和手动优先
## 涉及文件
notes/vision.py、notes/number.py、notes/templates/notes/index.html、notes/test_number.py、notes/test_number_flow.py、notes/test_vision.py、docs/11-number.md，reports/16-fast-tick.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 接入 WP15，notes/vision.py 对 NumberDetector 仅调用 frames.capture_number_frame，旧校准仍用 capture_frame。测试替身同时隔离两入口，严禁单测触及设备；调整 mock 并验证路径。前端保持串行，每次 tick 开始到下一次开始目标最小 250ms，按实际请求耗时扣除，不再固定等350ms，不追赶积压，拍摄错误需退避。座位变化时及时刷新页面状态（复用 poll，避免乱序，不改变写入串行），不因停用或手动导致迟到帧覆盖。不降任何识别阈值，保留两次独立 OCR 一致才选座，不缓存结果；在 NumberDetector 两次 update 间隔超过1.5秒则重置候选，防止长停顿前后拼接。错误、无座、手动暂停、音频同意不变。补测试，文档简明。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
