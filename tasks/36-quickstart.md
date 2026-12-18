# 任务：36-quickstart
- 负责人：Codex 原生子代理
- 分支：agent/36-quickstart
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
用户确认选座后一键开局识别，语音和M4各点一次开启。把原开新局按钮改为醒目“开局并识别”并自动启动号码和阶段票型，不自动录音/发模型。选座后不再多点。删除两个重复同意checkbox和阻塞文案。用明确按钮“开启语音转写”（/恢复）和“开启 M4 分析”作为用户主动授权，旁边保留必要简短用途说明、M4发送范围/费用。不要自动勾选或虚假声明别人已同意，接口 consent:true 只表示本人点击开启；不降低后端请求校验。允许已有局无发言人时一次点转写等待首位自动识别（可在前端本局待启动，可取消，暂停/隐藏/切局/关闭识别时清除；绝不猜座）。请将 M4 快捷开启放侧栏明显处，状态和停止容易找到；保留原AI分析视图。处理异步 busy/poll 防双开，失败有提示。避免影响旧功能，更新必要测试和 README。仅模拟测试，不实际启动。快速交付。
## 涉及文件
notes/templates/notes/index.html、notes/test_quickstart.py、notes/test_analyst.py、notes/test_desk.py、notes/tests.py、README.md、docs/36-quickstart.md、reports/36-quickstart.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/36-quickstart.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
