# 11 发言号码识别

Codex 原生子代理在 `agent/11-number` 完成，返工派发 0 次。任务指定 `gpt-6.3-astra`、`xhigh`，当前会话没有独立回显实际模型 ID 和强度。

新增独立模块、合成单测和使用说明。按括号间距及四字覆盖度验证唯一标签，再用本机 Tesseract 读取数字，检查位数和范围。仅候选座号跨帧保留。用 LANCZOS 将不同分辨率的文字区域恢复至基准尺寸。单字行模式读空时用单词模式复核，兼顾部分字体的「1」。

以下命令使用主库解释器，7 项单测通过。另用受限 PATH 执行 Tesseract 5.5.3，对内存手绘标签配合 Pillow 默认字体的 1–12 号做 4 种尺寸单帧验证，48/48 正确。

```sh
PYTHON=/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python
"$PYTHON" -B -m unittest notes.test_number -v
PATH=/usr/bin "$PYTHON" -B - <<'PY'
from notes.test_number import _frame
from notes.number import read_number
for w,h in ((1440,2560),(720,1280),(1080,1920),(2160,3840)):
 results=[read_number(_frame(str(i)).resize((w,h))) for i in range(1,13)]
 print(w, results, flush=True)
PY
git diff --cached --check
```

合成数据无法说明实机准确率。仅在本地使用合成图，未读取设备、运行旧采集脚本、操作游戏、录音、保存游戏画面、写真实笔记或推送。真机核对和后续接入交由主代理。

## 返工 1 · 警上发言

Codex 原生子代理在 `agent/11-police` 完成。任务指定 `gpt-6.3-astra`、`xhigh`，本会话无独立模型 ID 和强度回显。

新增「警」「上」字形和位置验证，后续「发言中」按实测位置右移 106 像素。普通发言、OCR 和两帧确认规则不变。新增警上连续帧、缩放、各字缺失及同宽错字拒识用例，9 项单测通过。仅用内存合成图，真机核对由主代理执行。

```sh
PYTHON=/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python
"$PYTHON" -B -m unittest notes.test_number -v
PATH=/usr/bin "$PYTHON" -B - <<'PY'
from notes.test_number import _frame
from notes.number import read_number
for shift in (0, -53):
    for size in ((1440,2560),(720,1280),(1080,1920),(2160,3840)):
        groups = [[read_number(_frame(str(i), shift, election=election).resize(size))
                   for i in range(1,13)] for election in (False, True)]
        print(shift, size, groups, flush=True)
        assert groups[0] == groups[1]
PY
git diff --cached --check
```

本机 Tesseract 验证两个位置、四种尺寸、每种标签 1–12 号，普通和警上结果逐项一致，合计正确 186 帧、拒识 6 帧、错号 0 帧。基准位置全对。左移 53 像素后，两种标签在 720×1280 都读空 9、11 号，在 1080×1920 都读空 9 号。保留拒识策略。主代理反馈实测警上 1、2 号通过。
