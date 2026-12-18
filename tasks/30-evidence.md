# 任务：30-evidence
- 负责人：Codex 原生子代理
- 分支：agent/30-evidence
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
单一纯函数 notes.evidence.snapshot(state:dict) -> dict，输入 json.loads(service.state(gid)) 的实际结构，长期记忆由现有本局已落库历史每次重新构建，含 board（name/roles/tips只支持两个已知板）、speeches列表（闭合非空转写，mic归本人，字段 ref='S'+id、seat、day、round、phase、text）、votes（已确认含弃票0，ref短且唯一、day kind round voter target tied）、claims（本局本板未撤回结构化说法展平加ref，不发备注历史）及 truncated 布尔。只发送上述必要字段，不含ID以外标识、昵称、真实时间、临时文字、手记、原始音频、待核对。转写掩码常见电话/邮箱/URL/密钥/长号码，文本任意不可信。控制总字节（UTF8 JSON紧凑<48KB，优先近期，兼顾各座旧轮，截断明示），稳定顺序便于摘要去重，修改/撤回应反映到新快照。无局安全返回空。测试模拟。WP31让M4做语义理解。
## 涉及文件
notes/evidence.py、notes/test_evidence.py、docs/30-evidence.md、reports/30-evidence.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/30-evidence.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
