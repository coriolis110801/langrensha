"""只运行模板里的控制逻辑。页面、网络、计时器和对局全部在内存模拟。"""
from pathlib import Path
import shutil
import subprocess
import unittest


PAGE = (Path(__file__).parent / "templates/notes/index.html").read_text(encoding="utf-8")
SCRIPT = PAGE.split("<script>")[1].split("</script>")[0]


def part(start, end):
    return SCRIPT[SCRIPT.index(start):SCRIPT.index(end, SCRIPT.index(start))]


CONTROLS = "".join([
    part("var app =", "function currentSeq"),
    part("function paintControls()", "function paintInterim()"),
    part("function historyLabel(", "function el("),
    part("const ai = name =>", "let view ="),
    part("async function createGame()", "function openEditor"),
    part('document.getElementById("btn-new").addEventListener', 'document.getElementById("filter").addEventListener'),
    part('document.addEventListener("visibilitychange"', "      paint();"),
])


class QuickstartTests(unittest.TestCase):
    def test_disclosure(self):
        notice = PAGE.split('id="quick-notice"')[1].split('id="btn-new"')[0]
        for text in ("参与者同意", "麦克风和游戏声音", "转写", "MiniMax ASR", "发言音频", "出境", "M4", "消耗额度"):
            self.assertIn(text, notice)
        self.assertNotIn('type="checkbox"', PAGE)
        self.assertIn('disabled>一键开局', PAGE)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_click_and_cancellation(self):
        before = """
        const assert = require("node:assert/strict");
        const elements = {}, events = {}, calls = [];
        const byId = id => elements[id] ||= {
          textContent:"", addEventListener(name, fn){this[name]=fn}, replaceChildren(){}, appendChild(node){this.last=node}
        };
        const document = {hidden:false,createElement:()=>({}), getElementById:byId, body:{getAttribute:()=>"csrf"},
          addEventListener:(name,fn)=>events[name]=fn};
        const window = {addEventListener(){}}, setTimeout = () => 0, clearTimeout = () => {};
        const paintSeats = () => {}, paint = () => paintControls();
        let row, frame, failOp, hold, count = 0, lastStateHeaders;
        const fetch = async (url, opts) => {
          const body = JSON.parse(opts.body || "{}"), op = body.op;
          if (op) calls.push(body);
          if (op && op === failOp) return {ok:false,status:400,json:async()=>({error:"模拟失败"})};
          let data = {ok:true};
          if (!op) {
            lastStateHeaders = opts.headers;
            Object.assign(data,{game:row,games:row?[row]:[]});
          }
          if (op==="new_game"){
            if (hold) await hold;
            row = {id:++count,status:"idle",selected_seat:null};
            data.game_id = row.id;
            if (body.review_audio) {
              data.review_token = "secret-" + row.id;
              row.review = {status:"waiting",pending:0};
            }
          }
          if (op==="review_off" && row?.id===body.game_id) delete row.review;
          if (["number","reuse","enable"].includes(op))
            Object.assign(data,{token:"mock",game_id:row.id,demo:false});
          if (op==="tick") {
            const seat = await frame;
            row = {...row,selected_seat:seat};
            Object.assign(data,{seq:body.seq,seat});
          }
          if (["start","resume","pause"].includes(op))
            row = {...row,status:op==="pause"?"paused":"live"};
          return {ok:true,json:async()=>data};
        };
        const click = id => byId("btn-"+id).click();
        const ops = name => calls.filter(c=>c.op===name);
        const settle = () => new Promise(resolve=>setImmediate(resolve));
        """
        after = """
        (async()=>{
          await poll();
          await click("new");
          app.mySeatPick = 2;
          await poll();
          assert.deepEqual(calls,[]);
          await Promise.all([click("new"),click("new")]);
          await click("new");
          assert.equal(ops("new_game").length,1);
          assert.equal(ops("new_game")[0].review_audio,true);
          assert.equal(lastStateHeaders["X-Review-Token"],"secret-1");
          assert.equal(byId("review-off").hidden,false);
          assert.equal(ops("number").length,1);
          assert.equal(ops("inspect").length,1);
          assert.deepEqual(ops("enable"),[{op:"enable",game_id:1,consent:true}]);
          assert.equal(byId("btn-cancel-wait").hidden,false);
          assert.equal(byId("badge-text").textContent,"等待发言");
          assert.equal(byId("badge-main-text").textContent,"等待发言");
          assert.match(document.title,/等待发言/);
          assert.match(byId("history").last.textContent,/等待发言/);
          assert.match(byId("start-hint").textContent,/尚未录音/);
          assert.equal(statusText({...row,id:99}),"待开始");
          assert.equal(statusText({...row,status:"live"}),"实时");
          frame = null;
          await recognize("tick");
          await poll();
          assert.equal(byId("badge-text").textContent,"等待发言");
          frame = 6;
          app.busy = true;
          await recognize("tick");
          app.busy = false;
          assert.equal(ops("start").length,0);
          await recognize("tick");
          await tail;
          await recognize("tick");
          assert.equal(ops("start").length,1);
          assert.equal(byId("badge-text").textContent,"实时");
          assert.doesNotMatch(byId("start-hint").textContent,/尚未录音/);
          assert.equal(ops("start")[0].game_id,1);
          assert.equal(ops("start")[0].consent,true);
          assert.equal(ops("start")[0].review_token,"secret-1");
          assert.equal(ops("start")[0].review_audio,true);
          await byId("review-off").onclick();
          assert.equal(ops("review_off").length,1);
          assert.equal(byId("review-off").hidden,true);
          assert.equal(ops("select").length,0);
          click("pause");
          await tail;
          assert.equal(session.mode,"paused");
          await click("resume");
          assert.equal(ops("resume").length,1);
          assert.equal(ops("resume")[0].consent,true);
          assert.equal(ops("resume")[0].review_audio,undefined);
          assert.equal(ops("resume")[0].review_token,undefined);
          click("pause");
          await tail;
          row = {...row,selected_seat:null};
          await poll();
          for (const cancel of [()=>byId("btn-cancel-wait").onclick(),suspendVision,closeVision,
              ()=>{document.hidden=true; events.visibilitychange(); document.hidden=false},
              ()=>byId("history").change({target:{value:"1"}})]) {
            await click("resume");
            assert.ok(voiceWait);
            assert.equal(byId("badge-text").textContent,"等待发言");
            let release;
            frame = new Promise(resolve=>release=resolve);
            const stale = recognize("tick");
            cancel();
            assert.equal(byId("badge-text").textContent,"暂停");
            release(9);
            await stale;
            await tail;
            assert.equal(voiceWait,null);
            assert.equal(ops("resume").length,1);
            row = {...row,selected_seat:null};
            await poll();
          }
          let release;
          hold = new Promise(resolve=>release=resolve);
          const interrupted = click("new");
          await settle();
          document.hidden=true; events.visibilitychange(); document.hidden=false;
          release();
          await interrupted;
          assert.equal(ops("enable").length,1);
          assert.equal(voiceWait,null);
          failOp = "number";
          await click("new");
          assert.equal(voiceWait,null);
          assert.match(v("warning").textContent,/模拟失败/);
          failOp = "enable";
          await click("new");
          await settle();
          assert.match(ai("quick-status").textContent,/模拟失败/);
          assert.ok(voiceWait);
          failOp = "start";
          frame = 5;
          await recognize("tick");
          await tail;
          await recognize("tick");
          await tail;
          assert.equal(voiceWait,null);
          assert.equal(ops("start").length,2);
          assert.match(byId("action-error").textContent,/模拟失败/);
          failOp = null;
          await click("new");
          assert.ok(voiceWait);
          const nOff = ops("review_off").length;
          document.hidden = true;
          events.visibilitychange();
          await settle();
          assert.equal(ops("review_off").length,nOff+1);
          assert.equal(voiceWait,null);
          await poll();
          assert.equal(lastStateHeaders["X-Review-Token"],undefined);
        })().catch(e=>{console.error(e);process.exitCode=1});
        """
        subprocess.run(["node"], input=before + CONTROLS + after, text=True, check=True, timeout=10)
