"""笔记页静态合同检查。Node 仅运行抽出的轮询和格式函数，不启动浏览器。"""

from pathlib import Path
import re
import shutil
import subprocess
import unittest


PAGE = (Path(__file__).parent / "templates/notes/index.html").read_text(encoding="utf-8")
SCRIPT = PAGE.split("<script>")[1].split("</script>")[0]


class DeskTests(unittest.TestCase):
    def test_controls_and_safe_rendering(self):
        ids = re.findall(r'\bid="([^"]+)"', PAGE)
        self.assertEqual(len(ids), len(set(ids)))
        for name in re.findall(r'(?:byId|getElementById)\("([^"]+)"\)', SCRIPT):
            self.assertIn(name, ids)
        for name in re.findall(r'\bv\("([^"]+)"\)', SCRIPT):
            self.assertIn("vision-" + name, ids)
        self.assertEqual(re.findall(r'data-view="(\w+)"', PAGE), ["timeline", "votes", "players"])
        self.assertNotIn("innerHTML", SCRIPT)
        self.assertIn('if (!observation && seg.end_ms != null)', SCRIPT)
        self.assertIn('if (dialog.open || byId("correct").open) return;', SCRIPT)
        self.assertIn("关闭识别也不会停止录音", PAGE)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_syntax_and_slow_loop(self):
        subprocess.run(["node", "--check"], input=SCRIPT, text=True, check=True)
        slow = SCRIPT[SCRIPT.index("let session ="):SCRIPT.index("function canRecognize")]
        labels = SCRIPT[SCRIPT.index("const phases ="):SCRIPT.index("const form =")]
        subprocess.run(["node"], text=True, check=True, input=slow + labels + """
          const assert = require("node:assert/strict");
          assert.equal(seatName(0), "弃票");
          assert.equal(seatName(null), "未知");
          assert.match(voteLabel({day:1, round:2, kind:"sheriff_vote", tied:true}), /警长票.*重投.*平票/);
          let complete, calls = 0, timer;
          const document = {hidden:false}, warning = {textContent:""};
          const v = () => warning;
          const visionRequest = (op, state) => {
            assert.equal(op, "inspect");
            assert.equal(state, session);
            calls++;
            return new Promise(resolve => complete = resolve);
          };
          const setTimeout = (fn, ms) => { assert.equal(ms, 600); timer = fn; };
          const clearTimeout = () => { timer = null; };
          (async () => {
            session = {mode:"running"};
            const first = inspect(session);
            assert.equal(calls, 1);
            assert.equal(timer, undefined);
            complete({warning:"ok"});
            await first;
            assert.equal(warning.textContent, "ok");
            const second = timer();
            assert.equal(calls, 2);
            stopFrames();
            session = {mode:"paused"};
            complete({warning:"stale"});
            await second;
            assert.equal(warning.textContent, "");
            assert.equal(timer, null);
            await inspect(session);
            assert.equal(calls, 2);
          })().catch(error => { console.error(error); process.exitCode = 1; });
        """)
