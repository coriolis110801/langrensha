# WP18 阶段识别 mini-RFC

只读取调用方提供的内存 RGB 图。模块不取帧、不保存图片、不读写笔记，也不判断阶段先后。

## 发言标签

复用现有 50 行裁片和字形匹配，在同一遍识别中保留座号及标签种类。连续两帧座号和种类都一致，且两次开始间隔不超过 1.5 秒，才同时确认座号和 `NumberDetector.confirmed_kind`。普通、警上、出局发言依次对应 `day`、`election`、`last_words`。首帧、切换、空帧和异常立即清空确认值。保留 `read_number(image)`、`update(image) -> (seat, None)` 和深拷贝行为，不增加 OCR 或取帧次数。

## 全图慢通道

`notes.phases.read_phase(image)` 返回 `PhaseReading(day, phase)`，两个字段可独立为 `None`。按 1440×2560 同比裁出两处，分别交给本机 OCR。纯函数解析识别结果，调用方决定何时采样、如何处理跨帧冲突。

- 天数只读顶部 x580–855、y0–207 的「第 N 天」或居中金色大号数字。要求正整数、位置和字形大小相符，歧义时留空。
- 阶段只读 x200–1240、y1510–1615 的当前横幅。用完整文案白名单区分警长投票、放逐投票、夜间和等待。拒绝历史、倒计时、局部命中及冲突。发言种类由快通道双帧确认，慢通道不选座。投票及夜间、等待的准确文案待 Lead 核对。

## 本机 OCR 与验证

`ocr/` 下脚本用 clang 构建 Objective-C 工具。通过标准输入传入 PNG，使用 Vision 的 `VNRecognizeTextRequest` 和 `zh-Hans`、`en-US`，标准输出只写 JSON。WP19 可调用 `notes.local_ocr.recognize_text(image)` 获取 `TextBox(text, left, top, right, bottom, confidence)` 元组。坐标相对输入图，以左上为原点，单位为像素。超时、构建缺失、输出异常给出明确错误，不影响号码识别。

用合成帧、模拟 OCR 和本机合成图验证同号换标签、旧接口、裁区缩放、倒计时和历史拒识、空结果及异常。真实截图由 Lead 核验。
