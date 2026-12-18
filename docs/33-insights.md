# 后台分析接口

本机页面使用 `POST /notes/analysis/`，请求头带 `Content-Type: application/json` 和当前 CSRF cookie 对应的 `X-CSRFToken`。不缓存响应。仅接受下表字段，禁止提交任意提示词或对局内容。

| op | 其他请求字段 | 行为 |
| --- | --- | --- |
| enable | game_id、consent=true | 用户明确同意后开启最新且未结束的一局，只发放内存凭证 |
| demo | 无 | 用户点击演示后发放独立凭证，只用固定虚构数据，不读笔记、不启动采音 |
| poll | token，真实局还需 game_id | 轮询并按证据变化触发后台任务。演示也需首次轮询 |
| refresh | 同 poll | 手动请求重新分析，仍受单飞和间隔限制。等待中继续 poll 即可 |
| disable | 同 poll | 使凭证失效，丢弃结果，不再发起调用。已发送的内容无法撤回 |

真实局和演示各有一个有效凭证，同类重新开启替换旧凭证。只在页面内存保留 token，切局、结束或关闭时停轮询并 disable，忽略旧响应。网关单次预算为 180 秒，运行中请继续轮询。连续 120 秒无有效请求后凭证失效。参数错误 400，会话失效或局不符 409，响应含 `ok:false,error`。非本机或 CSRF 无效返回 403，非 POST 返回 405，错误页可能是 HTML。

## 成功响应

| 字段 | 含义 |
| --- | --- |
| ok、demo、game_id | true、是否演示、真实局整数 ID 或演示时 null |
| token | 仅 enable 和 demo 成功时返回的随机字符串 |
| status | idle 刚开启，empty 无证据，waiting 等待间隔或其他任务，running 运行中，ready 已完成，error 失败，disabled 已关闭 |
| error、updated_ms | 安全中文提示或空串，模型结果更新时间为 Unix 毫秒，尚无结果时 null |
| truncated、stale | 快照是否截断，当前展示的模型结果是否早于新追加的证据 |
| players | [玩家分析](31-deduce.md)数组。按 score 降序，同分按 seat 升序。null 排最后，不计名次。分数仅为相对嫌疑 |
| conflicts、relations | [冲突和投票关系](31-deduce.md)数组，均含 seats、detail、refs |
| patterns | [本地票型提示](32-patterns.md)数组，模型失败时仍可查看 |
| references | 以 ref 为键的对象，值含 source 和 text。source 取 speech、vote 或 claim。text 为附天轮和座号的脱敏发言，或对票和玩家说法的结构化描述 |

无数据时数组为 `[]`，引用为 `{}`。所有正文按纯文本渲染。旧结果仅在原有证据未被更正或撤回时保留，stale 为 true 时提示正在更新。覆盖原引用的纠错会清除对应旧分析。

## 调度和数据边界

每次真实调用将[当前证据快照](30-evidence.md)和本地票型提示经 [SSH 网关](29-minimax.md) 发给 MiniMax。只传已结束的文字段、正式票、有效说法及板子规则，自动遮盖不能保证去除全部隐私。开启前应明确告知用户发送范围和目的地。后台取证不刷新采音心跳。真实和演示共用一次在途调用，发送起始至少间隔 15 秒。没有主动轮询不会自动续发，忙时由下一次轮询合并变化。同一输入失败后须手动刷新或等待证据变化。

`notes.insights.demo_snapshot()` 返回虚构证据。7 号首日说准备投 3，实际投 9，次日声称昨天已投 3。核对 S1、S2、V1E1-7 可区分意向与矛盾。7 号与 11 号两天分别同投 9、3，仅凭这些票无法判断谁先投、是否跟票或同阵营。
