# 任务：41-para
- 负责人：Codex 原生子代理
- 分支：agent/41-para
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及跨模块识别、数据归属及准确性，出错代价高
## 目标与验收
一键开局新实时：Sherpa 临时稿，按现有 _settle 分段在本机用 WP40 FunASR Paraformer-large 中文 model_quant.onnx 复听终稿，仅暂存限长内存 PCM，结束即释放。词表后处理覆盖镜子面、平民、验人、查杀、金水、银水、悍跳、倒钩、警徽流、退水、狼坑、魔镜少女、觉醒隐狼、奇迹商人、大狼牌。保留新终稿纠词前原文可核对（勿送入 M4 或影响旧库），不误改座号和否定。异常回退现有 ASR，界面能看实际使用。沿用 WP38/39，限模拟测试。Lead 提供 .models/para/{model_quant.onnx,tokens.json,am.mvn,config.yaml} 及依赖 onnxruntime, kaldi-native-fbank, pypinyin，优先验证 sherpa offline paraformer 兼容性，如不兼容使用自实现前端。尽快提交简短方案。
## 涉及文件
当前只写 ≤1 页 docs/41-para.md mini-RFC 和 reports/41-para.md，审核通过再实现。后续实现范围：asr/、notes/、requirements*.txt、docs/41-para.md、docs/41-para.md、reports/41-para.md。只改所列文件。
## 边界与完成
仅本工作区，必读相关已有代码和说明，禁操作游戏、真实采集、录音、保存画面、写真实笔记、改密钥或 .env、推送、删除分支。禁网络或真实模型调用（Lead单独验收），测试限虚构数据、模拟帧和临时数据库，Python /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python。不再派发。蓝图不清将缺项标 blocked 上报，勿猜测。报告 reports/41-para.md 写改动、命令验证、限制、模型 ID。提交允许文件 git add 和 git commit，勿 push。

## Lead 审核意见
通过。已确认 ONNX 元数据只有 onnx.infer，无 Sherpa 内嵌配置。按 WP40 一致的自实现前端，kaldi_native_fbank OnlineFbank hamming 16k snip_edges True dither=1.0 energy_floor=0 80 mel 25/10ms，幅值 int16，LFR 7/6，am.mvn；speech float32[1,T,560] speech_lengths int32[1]，输出 logits argmax 排除0,2再取 token_num - predictor_bias(1) 项，tokens.json 数组。依赖已装主目录 .venv，可读主目录 .models/para/ 配置和 .models/wp40-audio/audio/ 合成样音实测，不得碰其他数据。避免静音幻觉。实现测试提交。
