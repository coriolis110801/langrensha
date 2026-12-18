# 13 发言号码识别界面

Codex 原生子代理，任务指定 gpt-6.3-astra / medium，运行环境未单独提供模型版本核验信息。

已阅读 docs/03、06、07、08、11。移除预览、标记和校准弹窗及其快捷键拦截。当前发言人下方可主动开启号码识别，提示 MuMu 竖屏及两帧确认。显示等待、座号、暂停、异常，保留串行轮询、手动优先、继续和关闭。录音入口不变。

使用主库 .venv/bin/python 修改模板，执行以下检查通过。

- `sed -n '/^  <script>$/,/^  <\/script>$/p' notes/templates/notes/index.html | sed '1d;$d' | node --check`
- `node` 内存模拟 DOM、定时器和请求，核对初始无请求、number、tick 确认 8 号、暂停后忽略迟到的 3 号、reuse、disable。首次测试脚本使用本机 Node 不支持的赋值语法，改写测试脚本后通过。
- `git diff --check`

浏览器窄屏及快捷键实测由主代理执行。未操作游戏、录音、写真实笔记或保存画面。
