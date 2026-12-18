# 任务：只为号码识别提供窄区域快速取帧
- 负责人：Codex 原生子代理
- 分支：agent/15-fast-frames
- 模型：gpt-6.3-astra
- 推理强度：xhigh
- 选择理由：涉及识别可靠性或记录归属，错误代价高
## 目标
只为号码识别提供窄区域快速取帧
## 涉及文件
notes/frames.py、notes/test_frames.py、docs/06-frames.md，reports/15-fast-frames.md。只改列出的文件。先读相关代码、docs/03-notes.md 及已有阶段二文档。禁真实录音、操作游戏、写真实笔记、存游戏画面、推送、修改密钥。蓝图不清写 blocked。
## 验收标准
- [ ] 独立新增 capture_number_frame() 返回同尺寸 PIL RGB，基准 1440×2560 只取 y=1536..1585 的50行，贴到空白同尺寸画布（兼容原 read_number，不影响旧完整帧 API），其他尺寸或工具不支持则回退原 capture_frame，保留每次唯一实例、前后台焦点检查和所有安全限制。实测 _run(_ADB,'-s',serial,'exec-out','screencap | { head -c 16; tail -c +8847361 | head -c 288000; }') 返回 288016 字节，头部 4 little-endian uint32 = 1440,2560,1,1，RGBA，限定固定命令，校验长度格式等。不能因异常绕过焦点保护。测试用纯合成数据，不操作设备。不要改 vision 或 number，下一包接入。
## 完成后
报告写变更、命令、验证、遗留和实际模型。仅提交本任务文件。使用主库 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python，工作目录仅限当前 worktree。

## 返工意见 1
本机 toybox head -c 16 会实际消耗4096字节，图像偏移1020像素，必须改用已实测正确的固定命令 screencap | { dd bs=16 count=1 2>/dev/null; tail -c +8847361 | head -c 288000; }。保留长度和头部检查及焦点保护。同步测试、文档，追加报告。强度不变。
