# 07 发言标志识别

Codex 原生子代理，分支 `agent/07-speaker`。任务指定 `gpt-6.3-astra`、`xhigh`，会话未独立回显具体模型 ID。无返工派发。

新增 `notes.speaker.Detector`、8 项单测和接口说明。只保留小模板特征和必要状态，按标志中心搜索原图案与镜像，连续两次唯一命中才给出座号。

使用 `/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -B -m unittest notes.test_speaker notes.test_frames -v`，15 项全部通过。`git diff --cached --check` 通过。

另用同一解释器在内存中组合 3 种标志、6 个尺寸、4 个座号、6 个缩放宽度，先偏移再等比缩放。432 次单帧匹配座号均正确。不同分辨率下单独重绘极小标志时，个别形状因取整变化而漏判。阈值为合成测试初值，尚无真实样本验证。未接触真机、录音、写入笔记或存图。
