# MuMu 单帧读取

调用 `notes.frames.capture_frame()` 获取一张竖屏的 Pillow RGB 图像。失败时捕获 `FrameError`，向用户展示中文原因并跳过本次识别。模块不自动启动，不缓存或保存画面。

每次查询 MuMu 自带的 `mumutool info all`，要求 `return.results` 中恰好一个 `state=running` 的实例。只用随附的 adb 连接 `127.0.0.1`，只接受该实例返回的整数端口 1024–65535。每条命令限时 3 秒。

在 `exec-out screencap -p` 前后分别通过 `shell dumpsys window` 检查唯一的 `mCurrentFocus`，要求包名为 `com.netease.lrs` 且窗口相同。两次检查之间短暂切出又切回、未改变焦点的浮层仍可能无法检测。PNG 在内存中校验并转成 RGB，只支持单帧、宽小于高、最多 16,777,216 像素。

`notes.frames.capture_number_frame()` 仅供[号码识别](11-number.md)使用。固定命令在设备端截取原始 RGBA 数据的第 1536–1585 行（从 0 起），返回 16 字节头和 288,000 字节像素。仅接受四个小端无符号 32 位整数依次为 `1440, 2560, 1, 1` 的头。将这 50 行贴回 1440×2560 的 RGB 黑底图，原坐标不变。

设备端执行 `screencap | { dd bs=16 count=1 2>/dev/null; tail -c +8847361 | head -c 288000; }`。该设备上的 toybox `head -c 16` 会从管道读走 4096 字节，导致像素起点偏移 1020 个像素。用 `dd` 只读 16 字节后，`tail` 从第 8,847,361 字节开始输出，正好跳过 1536 行像素。

窄区域命令失败、数据长度或头部不符时，须先通过取帧后的焦点检查，再调用 `capture_frame()` 重新检查实例、连接和前后焦点并取完整 PNG。实例、连接或焦点检查失败均直接报错。
