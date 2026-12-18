# 任务：通过原有视觉接口直接按号码选座
- 负责人：Codex 原生子代理
- 分支：agent/12-link
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
通过原有视觉接口直接按号码选座
## 涉及文件
notes/vision.py、notes/test_vision.py、docs/08-vision.md，reports/12-link.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 仅在既有 POST /notes/vision/ 新增 op=number、game_id，复用 _activate(NumberDetector()) 返回 token，无校准、无预览、不自动启动录音。之后共用 tick/reuse/disable，score 为 null。手动选择暂停优先，失败清空，不允许旧请求覆盖。保留旧校准 API 以兼容，仅前端移除入口。按原有分段和同意逻辑，最小改动，不动数据库。依赖失败明确中文错误，临时库、假图、mock单测。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。
