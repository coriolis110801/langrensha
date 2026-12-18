# MiniMax 后台调用接口

`notes.minimax.infer(prompt: str) -> str` 为同步函数。由后台任务调用，调用期间请释放数据库和页面操作所需的锁。模块不接入页面，不读取笔记、令牌或配置文件，不自动重试。

一旦调用，提示词会通过 SSH 发往 `mac-mini`，并由远端 OpenClaw 网关交给 `minimax-portal/MiniMax-M4`。调用方负责确认授权及筛选可发送的内容。提示词以 UTF-8 原样写入标准输入。命令参数固定，禁用本机 shell 和交互登录，不走本地模型。标准错误直接丢弃。

连接超时 8 秒，收发、等待和解析共用 180 秒预算。提示词上限 256 KiB，标准输出最多 1 MiB，正文最多 128 KiB，均按 UTF-8 字节计。超限不截断。超时或读取超限会终止本机 SSH 子进程，无法由此确认远端任务是否取消。

仅接受退出码为零且顶层 ok 为 true、transport 为 gateway、provider 和 model 与指定路由一致的 UTF-8 JSON。返回 `outputs[0].text` 去掉首尾空白后的正文。输入无效、离线、超时、空响应和校验错误均抛出 `MiniMaxError`。调用方可展示其固定中文提示，不应记录提示词、正文或原始进程输出。

离线测试执行 `.venv/bin/python -m unittest notes.test_minimax -v`。测试替换进程创建，用内存管道模拟输入输出，不启动 SSH。
