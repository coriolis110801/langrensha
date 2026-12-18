# 27 板子笔记

Codex 原生子代理（任务指定 gpt-6.3-astra / medium，运行环境未单独提供模型标识），分支 agent/27-board-desk。

顶栏显示板名及来源，可手动切板或恢复自动。新增板子笔记页签、按板切换的说法表单、版本复核、撤回和历史、核对提示与玩家关联。未确认和暂不支持的板子不开放录入。

在本工作树运行以下命令。默认 Node 缺少 node:assert/strict，临时指定已安装的 Node 22 后两项测试均通过，含 JS 语法及慢轮询检查。

```sh
PATH="$HOME/.nvm/versions/node/v22.23.2/bin:$PATH" /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_desk
git diff --check
```

未触设备、真实游戏或笔记。浏览器实测由主代理负责。
