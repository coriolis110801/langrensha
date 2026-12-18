# 01-capture mini-RFC

## 决定
保持 macOS 15.4 与 CLT SDK 11.3。`capture/build.sh` 用 clang 生成 ad-hoc 签名、Bundle ID `local.werewolf.capture` 的 `capture/build/Capture.app`。运行时 `dlsym` `AudioHardwareCreateProcessTap`。Python 只拉起该应用。

## 两路
`mic` 只读当前默认输入并挂 IOProc，不写默认设备、不改音量、不静音。`game` 只匹配 MuMuEmulator 自身：在 `'prs#'` 进程对象上 `'pbid'` 精确等于 `com.netease.mumu.nemux.emulator`，或该对象的 `'ppid'` 与 `NSRunningApplication` 同一 bundle 的进程 ID 精确重合。`'ppid'` 是该进程自己的进程 ID，不沿父进程或子进程扩展。`initMonoMixdownOfProcesses:` 接收这些进程对象的 AudioObjectID，不是 Unix PID。没有对应 AudioObjectID 的应用不进入名单。随后 `setMuteBehavior:0`、`setPrivate:YES`。名单为空则不建 tap，stderr 说明，退出码 3。不用 `init*GlobalTapButExcludeProcesses:`。

私有聚合只放该 tap：`private`、`stacked=false`、`tapautostart=false`、`taps`（`uid`/`drift`）。`uid` 优先读 tap 的 `'tuid'`，否则 `'uid '`，再否则用描述里的 UUID。物理输出不进聚合，也不设为默认设备。无法建立或启动时钟则退出码 4，不改用全局 tap 或默认输出。

## 权限与协议
Info.plist 含 `NSMicrophoneUsageDescription` 与 `NSAudioCaptureUsageDescription`。`probe` 不申请权限。被拒时 stderr 指明 `mic` 或 `game`，并写明到「系统设置 → 隐私与安全性」打开麦克风或系统音频录制，退出码 2。不调用 `tccutil`。

命令：`probe` | `selftest` | `run`。stdout 只出 NDJSON：`{"source":"mic"|"game","ts_ms":<Unix毫秒>,"pcm":"<base64>"}`。20ms、单声道 16kHz s16le、640 字节。时间用回调 `mHostTime`，格式经 AudioConverter。回调只写入有界 SPSC 环，环满丢弃，不阻塞。stderr 一行一条诊断。`run` 直到 SIGINT、SIGTERM 或 stdin 关闭。清理：停 IOProc，销毁聚合，销毁 tap，释放 converter。

## 常量与验收
写死 `'prs#'` `'id2p'` `'ppid'` `'pbid'` `'tuid'`。本机系统 tap 列表是 `'tps#'`。`selftest` 不碰设备，两路合成不同波形，解码后均为 640 字节且内容不同。`probe` 不采集，前后默认设备、音量、静音与 tap 列表不变。

## blocked
无。
