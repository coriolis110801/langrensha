# WP43 第七阶段 实时战况
负责人 Codex 原生子代理，agent/43-situation，gpt-6.3-astra xhigh。涉及跨轮证据、撤回和云端分析，错误代价高。用户已授权立即开发。
## 目标与验收
沿用一键开局和已有 FunASR、MiniMax ASR、M4 流程，不增加操作。增加「实时战况」面板，3–5 句概括当前局势，按座号汇总观点、身份自称和查验、站边、认好和怀疑对象，区分单向质疑、相互对立、互保及身份对跳，跟踪跨轮变化、发言与实际票型差异及值得追问之处。已有证据可回查，区分事实、自述、推测和误听，不猜未发言玩家立场。已结束发言复核完成或本地回退后、票型变化时自动后台更新，等待期间保留上版并显示更新时间，修正撤回和切局避免残留。用合成/模拟数据验收，复用现有分析调用，不额外发送当前局数据。
## 范围
先只提交 ≤1 页 docs/43-situation.md mini-RFC 和 reports/43-situation.md，审核后实现限 notes/ 及上述文档。必读 notes/{deduce,evidence,insights,patterns}.py、笔记模板与关联测试。限独立工作区，仅虚构数据和临时库，不联网、不接触真实服务、设备、数据库、录音、凭据或 .env，不再派发。Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。报告注明改动、验证命令、模型、限制。git add 和 commit 允许文件，不推送。缺项先上报。
