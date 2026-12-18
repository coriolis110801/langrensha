# WP36 一键开局

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/36-quickstart`。按任务末尾用户最新要求实施。

- 选座后点「一键开局」即启动识别与 M4，等本局发言人座号确认后启动转写。按钮旁说明采音、发送范围、额度和参与者同意。移除两个复选框，保留后端校验、独立开关与 AI 分析视图。
- 仅在当前页面保留等待状态。取消、暂停识别、切局、隐藏、关闭识别均清除等待。模拟测试检查重复点击、迟到的识别结果、失败提示和恢复流程。
- 在本工作树执行以下命令，6 项通过，页面脚本语法检查包含在内。

```sh
PATH="$HOME/.nvm/versions/node/v22.23.2/bin:$PATH" /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_quickstart notes.test_analyst notes.test_desk -v
git diff --cached --check
```

仅使用内存替身。未运行带启动器的测试、连接设备、录音、联网、调用真实模型或写入真实笔记。识别、转写、M4 各自报告失败，已正常启动的部分继续工作。已经开始录音时，关闭识别不会停止录音。
