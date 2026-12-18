# 01-capture 报告

## 改动
新增 `docs/01-capture.md`。按任务只写 mini-RFC，未实现采集，未改其他文件。

## 验证
本机为 Mac M4、macOS 15.4（24E248）、arm64。CLT SDK 11.3，Swift 5.4（swiftlang-1205.0.26.9），clang 12.0.5，无 Xcode。Python 3.11.15 没有 PyObjC。

CoreAudio 可 `dlopen`。`AudioHardwareCreateProcessTap`、`AudioHardwareDestroyProcessTap` 均有符号。`CATapDescription` 含 `initMonoMixdownOfProcesses:`、`initMonoMixdownOfProcessesIDs:`、`setMuteBehavior:`、`setPrivate:`、`setProcesses:`。ScreenCaptureKit 需另行打开，方案不走这条路。

未打开录音，未改默认设备，未改系统设置。聚合键 `taps`、`tapautostart`、`uid`、`drift` 与选择子 `'prs#'`（0x70727323）、`'id2p'`（0x69643270）、`'ppid'`、`'pbid'`、`'tuid'` 对照公开 SDK 绑定核对。

## 遗留
实现等审核。当前 blocked：无。若实现时私有聚合设备缺少物理主时钟而不能启动，在该处标 blocked，不得改成全局采集或默认设备。

## 命令与模型
- `sw_vers`；`uname -m`；`xcrun --show-sdk-version`；`swift --version`；`clang --version`；`python3 --version`
- `python3 -c "import objc"`（ModuleNotFoundError）
- `/tmp/probe_audiotap`：只 `dlsym` 与列出类方法，不创建 tap
模型 ID：grok-4.7-xhigh
