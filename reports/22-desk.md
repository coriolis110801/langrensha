# 22-desk 回执

Codex 原生子代理，gpt-6.3-astra，medium，分支 agent/22-desk。

在笔记页接入独立的 inspect 慢轮询、天轮和阶段修正、时间线、票型校对与玩家档案。自动进轮继续识别，手动修正暂停识别，切局或隐藏页面关闭识别。保留采音同意和快捷键，增加录音独立运行提示。新增使用说明与静态合同、慢轮询模拟测试。

执行命令（在本工作区）：

```sh
sed -n '/<script>/,/<\/script>/p' notes/templates/notes/index.html | sed '1d;$d' | node --check
NOTES_DB=:memory: /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.test_desk notes.tests.NotesTest.test_ui_guards_and_launcher_command notes.test_archive notes.test_timeline
git diff --check
```

JS 语法和差异检查通过。单测 26 通过，1 跳过。旧启动器测试已通过页面断言，因 127.0.0.1:18766 已占用跳过启动步骤。未操作游戏、音频、真实数据库或浏览器，浏览器验收由 Lead 完成。
