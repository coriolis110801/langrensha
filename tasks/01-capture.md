# 任务：01-capture
- 负责人：cursor
- 分支：agent/01-capture
- 模型：grok-4.7-xhigh
- 推理强度：xhigh
- 选择理由：底层音频及权限
## 目标及验收标准
必读 README.md。Mac M4 macOS15.4，CLT SDK11.3 Swift5.4，无Xcode。设计并验证无需升级系统的双路独立本地采集，MuMuEmulator (com.netease.mumu.nemux.emulator) 输出独占进程过滤，麦克风单独采，绝不全局回退/改变默认设备/静音。优先用可在本机直接构建的 Objective-C 动态 API 或 PyObjC，稳定有 Info.plist 的 app，普通用户手动授权。向本地 Python 子进程调用方 stdout 输出 NDJSON {source:mic|game,ts_ms:Unix毫秒,pcm:base64单声道16kHz s16le}，诊断 stderr。提供设备探测不采集、合成双路自测、权限失败清晰提示、退出清理。核实可用工具，方案简明，尽快提交。
## 涉及文件
当前仅写不超过一页的 docs/01-capture.md mini-RFC 和 reports/01-capture.md，禁止实现。审核通过后实现范围为 capture/、docs/01-capture.md，以及 reports/01-capture.md，其他文件不可改。
## 完成后
报告写入 reports/01-capture.md，列改动、验证、遗留问题、命令和模型 ID。模糊处标 blocked。只提交允许文件，任务文件由 Lead 管理。禁止 push、删分支、改密钥/.env、操作真实数据库、启用真实录音或改系统设置。无需再派发。中文，简洁。

## Lead 审核
mini-RFC 通过。现在执行实现和自测，按上述实现范围修改，更新报告并提交。不要重复前期调研，精简实现，集中批量写文件和验证，不等其他人。
只需匹配 MuMuEmulator 自身（pbid 或 NSRunningApplication 精确匹配，ppid 是进程ID）。固定 capture/build.sh → capture/build/Capture.app/Contents/MacOS/Capture probe|selftest|run；回调做有界缓冲，避免阻塞。请直接实现，不做额外研究。

## 返工意见
第一轮：initMonoMixdownOfProcesses: 接受 Core Audio 进程 AudioObjectID，非 Unix PID。将 start_game 中 pids 改 processObjects 并用 numberWithUnsignedInt:matches[i].obj，删除 find_mumu 末尾 free(objs) 后添加 obj=0 的整个 for，保留前面双来源匹配。文档和报告改正。build、probe、selftest 验证。勿真实采集。
模型及强度不变。仅处理上述问题，直接按指定修改、自测、更新报告并提交。不要重新调研。
