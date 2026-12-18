# 狼人杀推理助手

这是一个基于Django的狼人杀推理助手程序，帮助好人通过逻辑推理来识别真正的警察和匪徒。

## 功能特点

- **双假设推理**：同时假设A和B谁是真正的警察，通过约束求解找出矛盾
- **实时推理**：每次添加新事件后自动重新推理
- **概率分析**：计算每个玩家是匪徒的概率
- **智能建议**：根据推理结果给出投票建议
- **数据管理**：完整的游戏事件记录和管理

## 游戏规则

- 12个玩家：1个警察，4个匪徒，7个好人
- 警察每晚可以查验一个人的身份
- 匪徒每晚可以杀死一个人
- 白天大家讨论并投票处决可疑的匪徒
- 匪徒会伪装成警察混淆视听

## 安装和运行

1. 安装依赖：
```bash
pip install -r requirements.txt
```

2. 运行数据库迁移：
```bash
python manage.py makemigrations
python manage.py migrate
```

3. 启动开发服务器：
```bash
python manage.py runserver
```

4. 访问 http://127.0.0.1:8000

## 发言笔记（本机语音转写与复盘）

### 启动方式

直接双击项目根目录的 `启动发言笔记.command`（或在终端执行 `./启动发言笔记.command`）：
- 使用项目 `.venv/bin/python`，以 `umask 077` 在 `127.0.0.1:18766` 启动单进程服务（无自动重载）。
- 启动就绪后自动打开 `http://127.0.0.1:18766/notes/`；若服务已在运行，仅打开网页，不重复启动。
- 启动后不会主动采集。演示模式仅识别内置样音，不播放声音。现场采集须先选定我的座位与当前发言人并勾选同意。采集中如需手动清空发言人，请先暂停。

### 按发言号码自动选座（可单独试用，不录音）

程序直接读取 MuMu 画面中的「【N号】发言中」「【N号】警上发言中」和「【N号】出局发言中」，支持 1–12 号，无需标记头像。画面只在内存中处理，只把裁出的数字传给本机 Tesseract，不保存画面。

**安装依赖**。只试选座需要 Python 3.11、项目基础依赖和带英文语言包 `eng` 的 Tesseract。已有虚拟环境可跳过第一行，已安装 Tesseract 可跳过第三行。最后检查语言列表中有 `eng`。无需编译音频组件或下载语音模型。

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
brew install tesseract
tesseract --list-langs
```

**离线自检**使用临时数据库和合成画面，不连接 MuMu。最后一组测试调用真实的本机 Tesseract，缺少程序或英文语言包时会跳过。日志中的 4xx 和 503 包含预期的异常，请以最终测试结果为准。合成画面不能反映实机准确率。

```bash
.venv/bin/python -m unittest notes.test_frames notes.test_speaker notes.test_vision notes.test_vision_flow notes.test_number notes.test_short_turns notes.test_number_flow -v
```

**用 MuMu 试选座**会在本机笔记库新增一局。

1. 只运行一个 MuMu 实例，将狼人杀保持在模拟器前台，使用 9∶16 竖屏，建议 1440×2560。
2. 打开发言笔记，选「我的座位」，点「开新局」。保持「待开始」，无需勾选采集同意，也不用点「开始采集」或「演示新局」。自动识别只支持最近新建且未结束的一局。
3. 点「开启号码识别」。连续两帧读到同一号码后，「当前发言人」会选中对应座号。换人首帧、没有发言标签、读不清或取帧失败时会清空选座。

**短发言仍可能漏选**。1440×2560 且画面格式匹配时只传回标签所在的 50 行，其他尺寸或不支持快速取帧时会改取整张 PNG。页面按顺序请求，目标间隔 250 毫秒，实际速度受取帧、文字识别和浏览器调度影响。两次识别开始时间相隔超过 1.5 秒时，从当前帧重新确认。只读到一帧就换人时不会选中，连续两帧都读成同一个错号时仍可能选错。

**手动接管**。直接点「当前发言人」下的座号，或在笔记页面按 `1`–`9`，`0` 选 10 号，`-` 选 11 号，`=` 选 12 号。使用快捷键时保持笔记页面在前台，焦点离开输入框、下拉框和弹窗。手动选座、暂停采集、换天或换轮都会暂停识别，同局可点「继续识别」。点「关闭」停止取帧并保留当前座位，切局或结束本局也会关闭识别。

**配合转写时**，开启或继续识别不会启动录音，关闭识别也不会停止录音。要停录请点「暂停」或「结束本局」。未选座时游戏声音不送入转写，麦克风仍记在本人名下。两帧确认有延迟，换人时可能漏字。低分辨率、布局或字号变化、文字遮挡都可能导致漏识或错记，发现座号不对请手动接管。

### 新装环境准备（仅新机器需要）

1. 使用 Python 3.11 创建项目虚拟环境并安装依赖：
```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-asr.txt
```

2. 编译本机音频采集组件（macOS arm64）：
```bash
./capture/build.sh
```

3. 下载中文流式识别模型、校验 SHA256 并解压到 `.models`：
```bash
mkdir -p .models
curl -fL -o .models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2 \
  https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2
echo "b3b309f7ce4a737195fcc6963ea19b0653a7d3401580af5ae0d3e284cbb71f0b  .models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2" | shasum -a 256 -c -
tar -xjf .models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2 -C .models
```
默认读取 `.models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01`，也可用环境变量 `NOTES_MODEL_DIR` 指定其他模型目录、`NOTES_DB` 指定笔记库路径。

4. 运行测试：
```bash
.venv/bin/python -m unittest asr.test_engine notes.tests -v
```

## 使用说明

### 1. 添加玩家
首先添加所有12个玩家，编号从1到12。

### 2. 记录夜晚查验
记录两个疑似警察的查验结果：
- 选择查验者（A或B）
- 选择被查验的玩家
- 记录查验结果（好人/坏人）
- 记录是第几夜的查验

### 3. 记录死亡事件
记录夜晚被杀或白天被处决的玩家：
- 选择死亡的玩家
- 选择事件类型（夜晚被杀/白天处决）
- 记录是第几夜/天

### 4. 添加主观判断
根据白天的讨论和分析，标记你认为的好人/坏人：
- 选择玩家
- 标记判断（好人/坏人）
- 记录判断理由

### 5. 查看推理结果
系统会自动：
- 比较两种假设（A是警察 vs B是警察）的可行性
- 计算每个玩家是匪徒的概率
- 给出推理建议和投票建议

## 推理逻辑

系统使用约束求解算法：

1. **约束条件**：
   - 总共有1个警察、4个匪徒、7个好人
   - 死亡的人不能是匪徒
   - 真警察的查验结果必须正确
   - 假警察的查验结果必须错误
   - 主观判断必须符合角色分配

2. **推理过程**：
   - 分别假设A和B是真正的警察
   - 应用所有约束条件求解
   - 如果某个假设无解，说明该假设错误
   - 分析可行解中每个玩家的角色概率

3. **结果分析**：
   - 如果A假设无解，则B是真正警察
   - 如果B假设无解，则A是真正警察
   - 如果都有解，需要更多信息来排除

## 技术栈

- **后端**：Django 4.2
- **推理引擎**：python-constraint
- **前端**：Bootstrap 5 + jQuery
- **数据库**：SQLite

## 文件结构

```
werewolf_game/
├── inference/                 # 推理应用
│   ├── models.py             # 数据模型
│   ├── views.py              # 视图逻辑
│   ├── forms.py              # 表单
│   ├── logic_engine.py       # 核心推理引擎
│   ├── urls.py               # URL配置
│   └── templates/            # 模板文件
├── werewolf_game/            # 项目配置
│   ├── settings.py           # Django设置
│   └── urls.py               # 主URL配置
├── manage.py                 # Django管理脚本
├── requirements.txt          # 依赖文件
└── README.md                 # 说明文档
```

## 示例场景

假设游戏进行到第2夜：

1. **夜晚查验**：
   - A查验3号，结果是好人
   - B查验7号，结果是坏人

2. **死亡事件**：
   - 第1夜：5号被杀
   - 第1天：2号被处决

3. **主观判断**：
   - 4号是坏人（通过发言判断）
   - 8号是好人（通过发言判断）

系统会分析：
- 如果A是警察：3号是好人，7号是坏人（B说谎）
- 如果B是警察：7号是坏人，3号是坏人（A说谎）

通过约束求解，系统会找出哪种假设更合理，并给出匪徒概率分析。

## 注意事项

- 确保输入的数据准确，错误的输入会影响推理结果
- 系统假设匪徒不会杀死自己的同伴
- 主观判断要基于白天的讨论和分析
- 随着游戏进行，添加更多信息可以提高推理准确性 