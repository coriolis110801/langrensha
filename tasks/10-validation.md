# 任务：第二阶段自动切换集成验证、使用说明
- 负责人：Codex 原生子代理
- 分支：agent/10-validation
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
第二阶段自动切换集成验证、使用说明
## 涉及文件
notes/test_vision_flow.py、README.md，reports/10-validation.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 独立合成不同座位标志，用临时库及mock取帧从真实接口校准、逐帧切座、误闪、多亮、手动优先、关闭验证。输出可复核的合成命中/拒识统计，禁止外推真机。README 写如何只测试视觉、布局条件、快捷键接管、原图保留与超时、漏字风险和关闭。无需启动正式服务，主代理全量回归。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。

## 验收补充
允许补充 requirements.txt 中的 numpy 依赖，与 requirements-asr.txt 对齐。允许 notes/tests.py 以测试前后数据库 stat 对比替代对主库文件必须不存在的假设（包括启动器用例），保留临时库隔离与其他断言，不读写真实数据内容。不要改业务代码。只暂存本包自己的文件。
