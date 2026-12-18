# 任务：04-desk
- 负责人：cursor
- 分支：agent/04-desk
- 模型：grok-4.7-medium
- 推理强度：medium
- 选择理由：边界明确的交互界面
## 目标及验收标准
直接实现已定设计。必读 docs/03-notes.md、notes/service.py。制作精致中文实时发言笔记页面 notes/templates/notes/index.html，内联原生 CSS JS，无外链，接通全部接口。浅暖纸色背景、墨绿强调、琥珀选中、小巧原创狼图标，左侧操作栏、右侧清晰时间线，窄屏紧凑适合与游戏并排。开局选我的座位1–12，选当前发言人，显式勾选参与者同意后才可真实采集，另有一键独立新局演示无需真实同意。显著显示实时/暂停/演示状态、天轮顺序、两路临时文字与终稿、计时和起止时刻。切座暂停恢复下天轮结束，按人筛选、历史局切换、改座位文字手记、导出。快捷键 1-9/0/-/= 对应1-12，空格暂停恢复、N下一天 R下一轮，仅页面焦点且不干扰输入及弹窗。轮询不破坏编辑，防XSS，CSRF，错误中文反馈。主站加入口。允许用 /Users/zhenyuli/workspace/github.com/coriolis110801/狼人杀/.venv/bin/python -m unittest notes.tests 测试，临时库；不用打开浏览器，由Lead验收。精简实现直接提交。
## 涉及文件
notes/templates/notes/、inference/templates/inference/base.html（只加入口）、notes/tests.py（仅替换缺模板断言为 200 验证）、.gitignore（加入 /.notes/ 和 /.models/），以及 reports/04-desk.md，其他文件不可改。
## 完成后
报告写入 reports/04-desk.md，列改动、验证、遗留问题、命令和模型 ID。模糊处标 blocked。只提交允许文件，任务文件由 Lead 管理。禁止 push、删分支、改密钥/.env、操作真实数据库、启用真实录音或改系统设置。无需再派发。中文，简洁。
