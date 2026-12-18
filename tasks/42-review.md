# 任务：42-review
- 负责人：Codex 原生子代理
- 分支：agent/42-review
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
用户指定选座后的一键开局保留临时稿 + 本机 FunASR 分段 + MiniMax ASR 后台复核 + M4。必须仅本人主动点击有音频/文字出境、额度、参与者同意明确说明的新按钮后授权本局，旧客户端、单独转写、旧局不默认发音频。保留停止控制。SSH mac-mini 远端 ~/.local/bin/minimax-asr 仅收指定 WAV 文件路径输出 JSON text/duration，固定命令、远端权限隔离临时 WAV、及时清理、无凭据、不读密钥、本机内存队列有界。仅发送有明确归属的本局发言，防串音，按局座段关联，错序/手改/停用保护，云端异常保留本地稿。防止重复送M4，原文保留，保守核对座号、否定差异。只用模拟测试，严禁接触真实游戏、真实服务、SSH 和网络，Lead 负责合成样音实调。尽快给范围明确的短方案。
## 涉及文件
当前只写 ≤1 页 docs/42-review.md mini-RFC 和 reports/42-review.md，审核通过再实现。后续实现范围：asr/、notes/、docs/42-review.md、reports/42-review.md、docs/42-review.md、reports/42-review.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/42-review.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

## Lead 审核意见
批准 mini-RFC，尤其注意声段就绪后再供 M4，状态页不反复携带音频，旧版页面不能触发音频发送。SSH BatchMode 严格验钥，避免在异常输出泄露文本或凭据。提供独立测试入口供 Lead 用合成样音调传输函数。尽快实现。
