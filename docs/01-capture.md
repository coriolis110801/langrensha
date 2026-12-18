# 01-capture mini-RFC

## 决定
保持 macOS 15.4 与 CLT SDK 11.3。clang 编固定 Bundle ID `local.werewolf.capture` 的 ad-hoc `.app`，运行时动态调用已有的 Core Audio Process Tap。Python 只负责拉起该应用。PyObjC 未安装，解释器也没有稳定授权身份。

## 两路
`mic` 读取当前默认输入设备并挂 IOProc，不写默认设备、不改音量、不静音。`game` 只对 `com.netease.mumu.nemux.emulator` 及其子进程（`'ppid'` 向上最多 8 层）的音频对象调用 `initMonoMixdownOfProcesses:`，`setMuteBehavior:0`，`setPrivate:YES`。进程名单来自 `'prs#'`，bundle 用 `'pbid'` 精确匹配。名单为空则不建 tap，stderr 说明后退出码 3。游戏路只用这一 mixdown，不调用 `init*GlobalTapButExcludeProcesses:`。

私有聚合设备只放该 tap：`private`、`stacked=false`、`tapautostart=false`，再 `AudioDeviceStart`。物理输出不进聚合，也不设为默认设备。

## 权限与协议
Info.plist 写 `NSMicrophoneUsageDescription` 与 `NSAudioCaptureUsageDescription`。`probe` 不申请权限，麦克风只读 `authorizationStatus`。被拒时 stderr 写明去「系统设置 → 隐私与安全性」打开麦克风或系统音频录制，退出码 2，并标明哪一路。不调用 `tccutil`。

stdout 行缓冲，只出 NDJSON：`{"source":"mic"|"game","ts_ms":<Unix毫秒>,"pcm":"<base64>"}`。帧 20ms，单声道 16kHz s16le，320 样本、640 字节；时间用回调 `mHostTime`，格式经 AudioConverter。stderr 一行一条诊断。`probe` 只读设备与 MuMu 进程；`selftest` 不碰设备，两路合成不同波形；`run` 直到 SIGINT、SIGTERM 或 stdin 关闭。清理：停 IOProc，销毁聚合设备，销毁 tap，释放 converter。

## 常量与验收
SDK 11.3 无 tap 头。本机已有 `AudioHardwareCreateProcessTap`。写死 `'prs#'` `'id2p'` `'ppid'` `'pbid'` `'tuid'` 与 `taps`、`tapautostart`、`uid`、`drift`、`private`。`selftest` 解码后两路都是 640 字节且内容不同；`probe` 前后默认设备与 tap 列表不变。只含 tap 的聚合设备若无法起时钟，标 blocked，不得改用全局 tap 或默认输出。

## blocked
无。
