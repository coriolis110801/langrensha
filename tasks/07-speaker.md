# 任务：纯内存可校准视觉识别，按座位标志位置匹配同一种发言图标
- 负责人：Codex 原生子代理
- 分支：agent/07-speaker
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
纯内存可校准视觉识别，按座位标志位置匹配同一种发言图标
## 涉及文件
notes/speaker.py、notes/test_speaker.py、docs/07-speaker.md，reports/07-speaker.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 提供 Detector(image, points, active, size) 输入 PIL RGB、points 为按座位1到N顺序的归一化坐标列表 [[x,y],...]，2-12位，active 为当前发言座号，size 为方形标志边长相对图宽比例 0.015-0.10。只保留小模板特征。无效、低对比度、初次不唯一用 ValueError 中文提示。Detector.update(image) 返回 (seat或None, score浮点0到1)，支持等比缩放、小偏移、左右镜像，连续两帧同一唯一匹配才返回座位，否则None，不保留旧号。合成测试含1-12、空白、多亮、比例变更、误闪。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
