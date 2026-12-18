# 任务：18-phases
- 负责人：Codex 原生子代理
- 分支：agent/18-phases
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
必读 notes/number.py、notes/frames.py、docs/11-number.md。做纯识别层，无数据库或接线。新增 notes/phases.py：识别警上、警长投票、普通白天(警下)、放逐投票、遗言、夜间/等待，拒绝历史消息/倒计时误判。保留 NumberDetector 兼容接口，额外暴露双帧确认后的发言标签种类，不能只同号不同类就确认，不降低速度。全图慢通道仅看顶部当前天数(1440x2560基准 x580..855 y0..207，观战图第3天 中间金色大号数字)和当前状态横幅 x200..1240 y1510..1615；提取文字用可复用本机苹果 Vision VNRecognizeTextRequest (zh-Hans,en-US,本机有SDK11.3 clang运行macOS15.4，用小ObjC helper stdin PNG stdout JSON 文字及框，上左原点，脚本构建，勿落盘图片；供 WP19 复用)。只用准确标签，不从历史文本猜。提供纯函数、测试及接口说明；真实截图调试由Lead完成。
## 涉及文件
当前只写 ≤1 页 docs/18-phases.md mini-RFC 和 reports/18-phases.md，审核通过再实现。后续实现范围：notes/number.py、notes/phases.py、notes/test_phases.py、notes/local_ocr.py、ocr/、docs/18-phases.md、reports/18-phases.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。测试限模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/18-phases.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

## Lead 审核意见
方案通过，执行实现。无阻塞，白名单按任务字面核验：警长投票、投票选警长、放逐投票、投票放逐、等待行动、天黑请闭眼、夜间等可含“中”与末尾…N秒；裸投票中为 voting 不猜类型。警长投票 sheriff_vote，放逐投票 exile_vote。后续据实测补充。无设备操作。

## Lead 审核意见
允许 notes/test_vision.py 等测试中仅调整 read_number 测试替身，保留全部覆盖。
