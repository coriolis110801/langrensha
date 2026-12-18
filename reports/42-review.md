# WP42 本局云端语音复核报告

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/42-review`。

第一阶段仅提交 [mini-RFC](../docs/42-review.md)。已核对一键开局、分段、清流、原文附表、状态与 M4 取证路径。执行 `git diff --cached --check`。待方案审核后模拟实现与验收，未使用 SSH、网络、真实设备、服务或对局数据。

## 实施与验证

按批准方案完成新局主动授权、短期凭证、云端停止控制、限定通道及队列、固定传输、本地原文与复核结果核对。复核结果按原文行 ID 合并。对座号、否定和 15 个关键术语采取保守保护，人工修改使该段尚未完成的任务失效。M4 等待对应段处理完毕。

以下命令通过，共 93 项离线测试。覆盖 4 分钟模拟等待与续期、超时及停用、手改、旧页面、跨局、迟到结果、静音、错序、回退、M4 取证及原有号码与阶段行为。HTTP 错误为预期模拟拒绝请求。

```sh
PATH="$HOME/.nvm/versions/node/v22.23.2/bin:$PATH" /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_review asr.test_para notes.test_speech notes.test_stage3 notes.test_desk notes.test_quickstart notes.test_analyst notes.test_vision notes.test_analysis_flow notes.test_insights notes.test_evidence notes.test_timeline notes.test_number
git diff --cached --check
```

本工作树仅模拟，未连接 SSH、网络、真实服务、对局或设备。Lead 另行用第一条合成样音验证传输入口，反馈约 3.65 秒返回「一号说的是镜子面，不是二号说的平民。」本次结果不能代表实战时延或准确率。已发音频无法撤回，排队已满或未通过核对时保留本地稿。手动编辑不会删除已保存的原始文字。

### 补充验收

Lead 提醒 M4 有机会在本人麦路待复核时先拿到本人游戏回声或未知座位时的麦路文字。新测试复现了该问题。新一键局现在先按局、天、轮、发言序号确定唯一声道，再过滤待复核段。旧版及手动创建的对局保持原有行为。关闭复核后也不会把这些本地文字补送。上述命令再次执行，共 94 项通过。
