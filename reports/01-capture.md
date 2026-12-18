# 01-capture 报告

## 改动
新增 `capture/build.sh`、`capture/Info.plist`、`capture/main.m`，并按实现更新 `docs/01-capture.md`。

`capture/build.sh` 生成 ad-hoc 签名的 `capture/build/Capture.app`（Bundle ID `local.werewolf.capture`）。命令为 `probe`、`selftest`、`run`。stdout 只出 20ms 单声道 16kHz s16le 的 NDJSON，诊断在 stderr。

`mic` 只读当前默认输入并挂 IOProc。`game` 只匹配 `com.netease.mumu.nemux.emulator` 自身：`'pbid'` 精确相等，或 `NSRunningApplication` 同一 bundle 精确匹配。`'ppid'` 当作该进程自己的进程 ID，传给 `initMonoMixdownOfProcesses:`，`setMuteBehavior:0`，`setPrivate:YES`。私有聚合设备只放这一路 tap。回调写入 32 槽有界环，满了就丢，不在回调里阻塞。退出时停 IOProc、销毁聚合设备和 tap、释放 converter。源码没有 `AudioObjectSetPropertyData`、全局 tap 或 `tccutil`。

## 验证
本机 macOS 15.4（24E248）、arm64。CLT SDK 11.3，Apple clang 12.0.5。`capture/build.sh` 无警告通过。`codesign` 标识为 `local.werewolf.capture`。`plutil -lint` 通过。Info.plist 含麦克风和系统音频录制说明。

`probe` 退出码 0，stdout 为空。结果含 `probe unchanged: yes`。默认输入 119 `BuiltInMicrophoneDevice`（静音 0，音量 0.654902），默认输出和系统输出 112 `BuiltInSpeakerDevice`（静音 0，音量 0.125000），tap 列表为空。进程前后用独立程序读到的默认设备、音量、静音、tap 列表和设备 UID 一致。

当时 MuMu 在运行，只匹配到自身：`pid=53877 object=172 via=pbid+app`。没有创建 tap。麦克风状态为 authorized，系统音频录制预检为 2（not-determined）。`probe` 没有申请权限。

`selftest` 退出码 0，不打开设备。4 行 NDJSON，mic 与 game 各 2 帧；base64 解码后都是 640 字节，两路内容不同，同路时间戳间隔 20ms。跑完后设备快照仍不变。错误参数退出码 1。未执行 `run`，未改系统设置。

## 遗留
未执行 `run`，所以没有验证真实采集、系统音频授权弹窗，也没有启动仅含 tap 的聚合设备。若聚合设备建不起来或起不了时钟，退出码 4，不改用全局 tap 或默认输出。

不采集 MuMu 子进程。出声进程如果不是模拟器本体，game 路不会包含它。传给 mixdown 的是 `'ppid'` 进程 ID；这条解释尚未用真实 tap 核对。

blocked：无。

## 命令与模型
- `./capture/build.sh`
- `plutil -lint`、`plutil -p`、`codesign -dv --verbose=2 capture/build/Capture.app`
- `capture/build/Capture.app/Contents/MacOS/Capture probe`
- `capture/build/Capture.app/Contents/MacOS/Capture selftest`
- 独立只读程序在 probe、selftest 前后对比默认设备、音量、静音、`'tps#'` tap 列表
- Python 校验 selftest 的 JSON、base64 长度和两路差异

模型 ID：grok-4.7-xhigh
