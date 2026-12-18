# WP37 警上号码与等待状态

Codex 原生子代理，gpt-6.3-astra，xhigh，分支 `agent/37-live-label`。

- 在合成画面中复现警上 11、12 号左括号被截断。将基准画面横向起点从 350 移至 250，右端仍为 1100（不含），保留 50 行高度、字距、完整标签与双帧确认。
- 当前局待转写时，侧栏、主栏、标题及历史列表同步显示「等待发言」。空帧保持等待并提示尚未录音，取消或转为实时后清除。
- 新增用例修复前失败。修复后以下 20 项模拟测试全部通过，覆盖左括号 x=333、边缘 x=250、噪声及残字拒识、实时与其他局状态隔离。

```sh
PATH="$HOME/.nvm/versions/node/v22.23.2/bin:$PATH" /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_number notes.test_quickstart notes.test_desk notes.test_analyst -v
git diff --cached --check
```

仅使用内存合成标签、模拟 OCR 和模拟页面请求。未接触真实对局、数据库、游戏、录音或运行服务。当前服务未变更，真实画面识别效果仍待后续核验。
