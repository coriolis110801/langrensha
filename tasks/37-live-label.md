# 任务：37-live-label
- 负责人：Codex 原生子代理
- 分支：agent/37-live-label
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
已批准紧急修复。实战安卓1440x2560警上11号左括号在333..348、两1在355..377/385..407，号414..459，右括号466..481，警上发言中519..776，旧350起截断。只调整号码读取横向范围（建议x250..1100，保留50行，规避头像/噪声，其他逻辑不退化），测试警上11/12、边缘和误识。笔记页面本局voiceWait时状态由待开始改“等待发言”或“识别中”，清晰显示未录音，不能把已录音显示成等待，没发言时保留等待，更新文档。严禁影响运行中的本局、不允许接触正式库/服务或启动器/真实画面和声音。仅临时模拟测试，简洁快速。
## 涉及文件
notes/number.py、notes/templates/notes/index.html、notes/test_number.py、notes/test_quickstart.py、docs/11-number.md、docs/37-live-label.md、reports/37-live-label.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/37-live-label.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
