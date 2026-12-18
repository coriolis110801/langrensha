# 发言号码识别

`notes.number.read_number(image)` 读取单帧 RGB 画面的「【N号】发言中」，返回 1–12 或 `None`。每个识别会话新建 `NumberDetector()`，逐帧调用 `seat, score = detector.update(image)`。连续两帧同号才返回座位，换人首帧、缺字或识别不清立即清空，`score` 恒为 `None`。检测器只保留上一帧候选座号，支持深拷贝。取帧失败时调用方应重置检测器。

本机需安装 Tesseract 和英文语言包 `eng`。macOS 可用 `brew install tesseract`，并用 `tesseract --list-langs` 检查。程序搜索 PATH、`/usr/local/bin` 和 `/opt/homebrew/bin`。缺少程序、运行失败、超时或输入无效时显示 `ValueError` 中的中文提示。

按 1440×2560 基准取竖屏指定区域，支持同比缩放和行内水平平移。核对括号间距、数字数量和「号发言中」四个字形，仅将数字二值图通过内存管道传给本机 OCR。每次调用限时 2 秒，单个数字读空时再试一次。输出须为位数一致、无前导零的合法座号。

不保存画面。布局、字号变化或文字遮挡可能造成漏判，连续误读同一数字仍可能错记。两帧确认会延迟换座，空档可能漏字。
