# 04-desk 报告

## 改动
- `notes/templates/notes/index.html`：中文发言笔记页，样式和脚本都写在页内，无外链。浅暖纸色、墨绿强调、琥珀选中，页头是原创几何狼标。左侧操作，右侧时间线；窄屏仍左右分栏。
- 开局先选我的座位 1–12。当前发言人可切换或清空。勾选「参与者已同意」后才能开始或恢复真实采集。`演示新局` 一次点击会新建一局并 `start_demo`，不要求勾选同意。接口仍要求 `consent: true`，页面只在这次演示请求里带上，不把它当成现场同意。
- 显著标出实时、暂停、演示、待开始、已结束，以及天、轮、顺序。麦和游戏两路临时文字与终稿分开。已结束段显示起止和时长；进行中的本机时间段就地累加，轮询不重绘这段时长。
- 暂停、恢复、下一天、下一轮、结束、按座位筛选、切换历史局、修改已结束段的座位/终稿/手记、导出 Markdown。麦的座位在弹窗里锁定。
- 快捷键：`1–9`、`0`、`-`、`=` 对应座位 1–12；空格暂停或恢复；`N` 下一天，`R` 下一轮。仅当前窗口有焦点时生效，输入框、下拉框和修改弹窗中不触发。
- 轮询约每秒一次，兼作心跳。编辑弹窗单独保存，刷新时间线不改写正在编辑的文字。用户内容只用 `textContent`。写操作带 `X-CSRFToken`。失败显示接口返回的中文原因，网络失败另有中文提示。
- `inference/templates/inference/base.html` 导航增加「发言笔记」。
- `notes/tests.py` 把缺少模板的两处断言改成 `GET /notes/` 与 `REMOTE_ADDR=::1` 均返回 200。
- `.gitignore` 增加 `/.notes/` 和 `/.models/`。

## 验证
`/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.tests -v`

6 项通过，约 5.2 秒。临时库。结束后没有 `db.sqlite3`，也没有 `.notes/history.sqlite3`。

另用测试客户端渲染 `GET /notes/`：200，CSRF cookie 与页面 token 都在，正文无 `http://` / `https://`。`reverse('notes-index')` 为 `/notes/`。未开浏览器，未启动真实采集。

中间有一次整套测试里，`test_failed_capture_hides_stderr_and_replays` 在演示模型加载后得到「模型目录不存在」而不是退出码 2 的权限文案。假采集进程若超过 `capture.py` 里 1 秒探测窗口仍未退出，就会落到模型目录检查。单独重跑该测试，以及随后的整套测试，均通过。本次不能改 `capture.py`。

## 遗留
未做真实麦克风和系统音频。本 worktree 没有 `.models` 与编好的 `Capture.app`，演示和假采集依赖测试里指向仓库外模型目录的环境变量。页面未在浏览器里点过。

blocked：无。

## 命令与模型
- `"/Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python" -m unittest notes.tests -v`

模型 ID：grok-4.7-medium
