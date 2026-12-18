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
