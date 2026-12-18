# WP41 接入报告

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/41-para`。

第一阶段仅提交 [mini-RFC](../docs/41-para.md)。已核对 `asr/engine.py` 的分段、`notes/capture.py` 的发布与换人、笔记库、状态接口、时间线和分析取证路径。检查命令为 `git diff --cached --check`。

待审核后实现和模拟验证。尚未加载模型、调用真实设备、接触服务或修改真实笔记。需 Lead 提供 WP40 模型与 Sherpa 离线接口兼容性验证结果。

## 实施与验收

审核通过后按 WP40 确认的输入输出实现自有 FBank、LFR、CMVN 和 ONNX Runtime 复听。沿用 Sherpa 分段与 WP38 换人机制，异常、空结果回退，限制两路内存。纠词覆盖任务所列 15 个术语，采用明确易混词和局部语境，未引入通用拼音模糊匹配。新段纠词前原文和实际来源写入独立附表，时间线可展开，手改、M4 和导出各自保持原有路径。

以下命令共 66 项通过。覆盖双路隔离、20 秒上限、清流、静音、降级、原文与 M4 隔离、阶段和页面。部分 HTTP 错误为预期模拟拒绝。

```sh
PATH="$HOME/.nvm/versions/node/v22.23.2/bin:$PATH" /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest asr.test_para asr.test_engine.EngineTest.test_init_rejects_bad_model_dir notes.test_speech notes.test_stage3 notes.test_desk notes.test_quickstart notes.test_analyst notes.test_analysis_flow notes.test_vision notes.test_number notes.test_timeline
git diff --cached --check
```

另按审核授权使用同一 Python 解释器通过标准输入运行本地合成样音检查。以 `wave` 读取主仓库 `.models/wp40-audio/audio/01.wav` 至 `24.wav`，将 int16 除以 32768，依次运行 `Paraformer(root / "para")(samples)` 和 `correct_speech(raw)`。本次首次加载约 3.26 秒，单条复听约 0.11–0.21 秒。24 条中只有第 8、9、24 条被纠词，依次将「查沙」「饮水」「奇迹伤人」修正为「查杀」「银水」「奇迹商人」。座号与否定保持不变，20 秒合成静音返回空。未调用真实设备、真实对局、服务或外部模型。合成样音不能代表实战准确率，低音量及流式空段可能漏听。
