# WP18 阶段识别

执行者为 Codex 原生子代理，模型 `gpt-6.3-astra`，推理强度 `xhigh`。当前仅提交 `docs/18-phases.md` 方案与本报告。

已执行 `cat tasks/18-phases.md`、`cat notes/number.py notes/frames.py docs/11-number.md`、`cat notes/test_number.py`，用 `rg` 核对项目中的现有标签。用 `git diff --cached --check` 检查文档。此轮未改代码，未运行实现测试，未读取真实画面或笔记。

实施待审核。投票及夜间、等待的精确横幅文案在现有项目中缺失，这部分白名单标记为 blocked，待 Lead 核实。已知的三种发言标签、天数裁区和 OCR 接口均已写入方案。

## 实现与复核

Lead 审批通过，明确白名单、金色数字补读和测试模拟调整，前述 blocked 已解除。未返工。执行者和模型同上。

- 在现有字形匹配中保留发言类型，按座号和类型双帧确认。保持 `read_number`、`update`、深拷贝和原快通道。仅同步调整 `notes/test_vision.py` 对内部函数的模拟，保留全部原断言。
- 新增顶部天数和当前横幅识别、两个纯文本解析函数、可复用本机 Vision 工具及合成测试。构建产物在忽略目录内，不随代码提交。
- 用 `./ocr/build.sh` 构建，本机合成中文横幅可读，左上坐标正确。Vision 可能漏读单个数字或将 1 误读成右括号，故限制在顶部居中金色大字区域用已有 Tesseract 数字白名单补读。仅对内存合成图测试。
- 在 worktree 根目录运行下列命令，59 项通过。日志中的 4xx、503 均来自接口错误路径测试。用 `git diff --cached --check` 检查提交内容。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_phases notes.test_number notes.test_short_turns notes.test_vision notes.test_vision_flow notes.test_number_flow notes.test_frames notes.test_speaker -q
```

对 `git show 6eacea4:notes/number.py` 和本次实现，模拟 Tesseract 查找和数字识别，交替运行 6 批，每批普通、警上、出局合成图各 100 帧，按批次算每帧平均耗时后取中位数。基线 0.3623 毫秒，本次 0.3583 毫秒。该测量不含实际取帧和 OCR，无法推断真机时延。

未操作设备、录音、保存画面、写入真实数据或推送。真实截图交由 Lead 复核。仅覆盖已批准文案，布局变化、色偏、遮挡及 OCR 错字仍可能导致误识或漏识。未接入调度、数据库或页面。
