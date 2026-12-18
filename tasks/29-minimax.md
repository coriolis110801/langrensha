# 任务：29-minimax
- 负责人：Codex 原生子代理
- 分支：agent/29-minimax
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
单模块 notes.minimax.infer(prompt:str) -> str 用固定 argv ssh -T -o BatchMode=yes -o ConnectTimeout=8 mac-mini '~/.openclaw/bin/openclaw infer model run --gateway --model minimax-portal/MiniMax-M4 --prompt-stdin --json' 传 UTF8 stdin，绝不拼 prompt 到命令，禁止shell，禁local/读令牌/改配置。限定总超时(60s)与输入输出，分离stderr，验证 stdout JSON 顶层 ok=true,transport=gateway,provider=minimax-portal,model=MiniMax-M4,outputs[0].text 非空，只返回正文。异常统一安全 MiniMaxError 中文离线/超时/空/错误，勿泄露内容，测试mock。上层WP33后台执行，本包不接UI。
## 涉及文件
notes/minimax.py、notes/test_minimax.py、docs/29-minimax.md、reports/29-minimax.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/29-minimax.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
