# WP33 后台分析 mini-RFC

## 页面契约

只允许本机、CSRF 保护的 `POST /notes/analysis/`，JSON 按操作白名单取参，禁止传提示词和对局内容。默认关闭。

- `enable` 传 game_id、consent=true，仅最新未结束局。只创建本页随机内存 token，不发送。独立 `demo` 创建虚构会话，不传局号，不读笔记或启动采音。
- `poll`、`refresh`、`disable` 携带 token，真实局另传 game_id。页面主动轮询才可触发分析。刷新允许手动重试，关闭使凭证失效。切局、关闭页面须停轮询并请求关闭。已发请求无法撤回。
- 成功响应含 ok、demo、game_id、status、error、updated_ms、truncated、players、conflicts、relations、patterns、references。仅创建时返回 token。status 为 idle、empty、waiting、running、ready、error 或 disabled。players 按嫌疑降序，同分按座号，null 置后且不计名次。后三类记录沿用 WP31、32 结构。references 按 ref 查来源与原文。失效返回 409，参数错误返回 400。

## 隔离与调度

在数据库锁内取最新局、已结束段及现有摘要所需数据，不调用刷新采音心跳的 state。锁外执行 WP30 快照、WP32 票型和 WP31 请求构建。演示用固定虚构输入走同一流程，7 号准备投 3 实投 9，次日声称昨天投 3，11 号与 7 号连续两轮同投。

以快照摘要去重，空证据不调用。后台单飞，自动调用起始至少间隔 15 秒。忙时合并变化，后续有效轮询只发最新证据。相同失败不自动重试。发前及回写复核会话、当前局和证据，旧结果不发布。远程等待不持锁，状态仅驻内存。异常只给安全中文提示，保留本地可核对票型。

用临时库、模拟网关和 Django Client 验证同意、鉴权、并发、去重、更正、失效、超时、演示隔离和证据引用。
