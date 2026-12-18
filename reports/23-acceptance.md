# WP23 第三阶段收尾

Codex 原生子代理，模型 `gpt-6.3-astra`，强度 `xhigh`，分支 `agent/23-acceptance`。返工 0 次。

新增 `notes/test_stage3.py` 三项 Django 跨模块回归，覆盖合成发言标签、阶段、警长与放逐、平票重投、切天和回看、公告校对、玩家档案、模拟转写、更正及导出。README 补充 `./ocr/build.sh`、实际页面操作、限制与隐私说明。验证范围见 `docs/23-acceptance.md`。

在本工作区执行以下命令。

```sh
/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_stage3 -v
PATH="$HOME/.nvm/versions/node/v22.23.2/bin:$PATH" /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_stage3 notes.test_number_flow notes.test_vision_flow notes.test_desk -v
git diff --cached --check
```

新增 3 项全部通过。兼容检查首次使用默认 Node.js 14.17.4，缺少 `node:assert/strict`，原页面脚本测试报错。仅对本次命令使用已安装的 Node.js 22.23.2，9 项全部通过，未改全局设置。未操作游戏、录音、保存画面、写真实笔记或推送。真实观战与全量回归由 Lead 单独验证。
