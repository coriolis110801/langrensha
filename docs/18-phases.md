# 当前阶段与天数识别

模块只处理内存中的 RGB 图，不取帧、不写笔记。发言使用原来的快速裁片。天数和横幅需要调用方另传完整竖屏图，不在发言识别循环中运行 Vision。

## 发言标签

`notes.number.read_number(image)` 仍返回单帧座号或 `None`。调用 `seat, score = detector.update(image)` 后读取 `detector.confirmed_kind`。连续两帧座号、种类相同且开始时间相隔不超过 1.5 秒才同时确认。普通发言为 `day`（警下），警上发言为 `election`，出局发言为 `last_words`（遗言）。换人、换类、空帧、异常或间隔过长立即清空确认值，`score` 恒为 `None`。取帧失败后由调用方重置检测器。

## 全图与纯函数

在 macOS 项目根目录执行 `./ocr/build.sh`，需本机 clang 和 macOS SDK。数字补读沿用 [Tesseract 和英文语言包](11-number.md)。`notes.phases.read_phase(image)` 返回 `PhaseReading(day, phase)`。两个字段可独立为 `None`，不沿用前帧。布局按 1440×2560 同比缩放，以下像素范围不含右、下边界。

- 天数只读顶部 (580, 0) 至 (855, 207)。`parse_day(text)` 只接受完整「第 N 天」，N 为一至两位正整数。孤立数字须符合中间金色大字的位置和大小。Vision 漏字或将细长的 1 读成右括号时，可用中央金色笔画掩码交给 Tesseract 补读。
- 阶段只读横幅 (200, 1510) 至 (1240, 1615)。`parse_banner(text)` 匹配下表完整文案，允许「中」和末尾「…N秒」，只写「投票中」保留未定类型。历史、裸倒计时、其他文案和冲突行均返回 `None`。

| 横幅 | phase |
| --- | --- |
| 警长投票、投票选警长 | `sheriff_vote` |
| 放逐投票、投票放逐 | `exile_vote` |
| 投票中 | `voting` |
| 夜间、天黑请闭眼 | `night` |
| 等待行动 | `waiting` |

## 复用本机 OCR

`notes.local_ocr.recognize_text(image)` 接收 RGB 裁片，返回由 `TextBox(text, left, top, right, bottom, confidence)` 组成的元组。坐标相对输入裁片，以左上为原点，右、下边界不含在框内。无文字时返回空元组，工具缺失、超时或输出无效时抛出 `ValueError`。

`ocr/build/vision-ocr` 接收标准输入的一张 PNG，使用 Vision 的 `VNRecognizeTextRequest`（zh-Hans、en-US），标准输出 JSON 数组，每项字段与 `TextBox` 同名。图片只在内存中处理。版式、字体、遮挡和 OCR 误识均可能导致错读或漏读。
