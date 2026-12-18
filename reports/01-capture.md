# 01-capture 报告

## 改动
`capture/main.m`：`initMonoMixdownOfProcesses:` 改为接收 Core Audio 进程 AudioObjectID。`start_game` 的数组改为 `processObjects`，元素是 `numberWithUnsignedInt:matches[i].obj`。`find_mumu` 删除 `free(objs)` 之后把 `obj` 写成 0 再补进名单的循环；仍只在 `'prs#'` 进程对象上做 `'pbid'` 与 `NSRunningApplication` 双来源匹配。`docs/01-capture.md` 改为同一口径。

其余保持：`capture/build.sh` 生成 ad-hoc 签名的 `capture/build/Capture.app`（Bundle ID `local.werewolf.capture`）。命令为 `probe`、`selftest`、`run`。stdout 只出 20ms 单声道 16kHz s16le 的 NDJSON，诊断在 stderr。

`mic` 只读当前默认输入并挂 IOProc。`game` 只匹配 `com.netease.mumu.nemux.emulator` 自身。`'ppid'` 只用来和运行中应用的进程 ID 对齐，是该进程自己的进程 ID，不传给 mixdown。随后 `setMuteBehavior:0`、`setPrivate:YES`。私有聚合设备只放这一路 tap。回调写入 32 槽有界环，满了就丢，不在回调里阻塞。退出时停 IOProc、销毁聚合设备和 tap、释放 converter。源码没有 `AudioObjectSetPropertyData`、全局 tap 或 `tccutil`。

## 验证
本轮 `./capture/build.sh` 无警告通过。`codesign` 标识为 `local.werewolf.capture`。`plutil -lint` 通过。

`probe` 退出码 0，stdout 为空，`probe unchanged: yes`。默认输入 119 `BuiltInMicrophoneDevice`（静音 0，音量 0.654902），默认输出和系统输出 112 `BuiltInSpeakerDevice`（静音 0，音量 0.125000），tap 列表为空。MuMu 仍只匹配自身：`pid=53877 object=172 via=pbid+app`，object 非 0。没有创建 tap。麦克风 authorized，系统音频录制预检 2（not-determined）。`probe` 没有申请权限。

`selftest` 退出码 0，不打开设备。4 行 NDJSON，mic 与 game 各 2 帧；base64 解码后都是 640 字节，两路内容不同，同路时间戳间隔 20ms。错误参数退出码 1。未执行 `run`，未改系统设置。

## 遗留
未执行 `run`，所以没有验证真实采集、系统音频授权弹窗，也没有启动仅含 tap 的聚合设备。若聚合设备建不起来或起不了时钟，退出码 4，不改用全局 tap 或默认输出。

不采集 MuMu 子进程。出声进程如果不是模拟器本体，game 路不会包含它。mixdown 名单已改为进程 AudioObjectID；尚未用真实 tap 核对。

blocked：无。

## 命令与模型
- `./capture/build.sh`
- `plutil -lint`、`codesign -dv --verbose=2 capture/build/Capture.app`
- `capture/build/Capture.app/Contents/MacOS/Capture probe`
- `capture/build/Capture.app/Contents/MacOS/Capture selftest`
- Python 校验 selftest 的 JSON、base64 长度和两路差异

模型 ID：grok-4.7-xhigh
