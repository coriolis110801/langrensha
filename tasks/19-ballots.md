# 任务：19-ballots
- 负责人：Codex 原生子代理
- 分支：agent/19-ballots
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
单模块 read_ballots(image) 识别官方票型一览与房间信息紧凑公告。返回 tuple[Ballot,...]，字段 kind sheriff_vote/exile_vote、day（警长1，放逐须有明确天，未知None）、round（普通1，明确重投按证据，轮次不明None）、votes（tuple[(投票人,目标),...] 1..12，明确弃票0）、source、tied。保守去重拒绝冲突，勿推测；测试。可使用 /tmp/lrs-seat-shapes-3.json 仅数字特征，不存游戏截图。
## 涉及文件
notes/ballots.py、notes/seat_shapes.py、notes/test_ballots.py、docs/19-ballots.md、reports/19-ballots.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。测试限模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/19-ballots.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。
