# MuMu 单帧读取

调用 `notes.frames.capture_frame()` 获取一张竖屏的 Pillow RGB 图像。失败时捕获 `FrameError`，向用户展示中文原因并跳过本次识别。模块不自动启动，不缓存或保存画面。

每次查询 MuMu 自带的 `mumutool info all`，要求 `return.results` 中恰好一个 `state=running` 的实例。只用随附的 adb 连接 `127.0.0.1`，只接受该实例返回的整数端口 1024–65535。每条命令限时 3 秒。

在 `exec-out screencap -p` 前后分别通过 `shell dumpsys window` 检查唯一的 `mCurrentFocus`，要求包名为 `com.netease.lrs` 且窗口相同。两次检查之间短暂切出又切回、未改变焦点的浮层仍可能无法检测。PNG 在内存中校验并转成 RGB，只支持单帧、宽小于高、最多 16,777,216 像素。
