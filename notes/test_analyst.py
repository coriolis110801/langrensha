"""单独执行笔记页的分析脚本。DOM、定时器、请求全部为内存替身。"""
from pathlib import Path
import shutil
import subprocess
import unittest


PAGE = (Path(__file__).parent / "templates/notes/index.html").read_text(encoding="utf-8")
PANEL = PAGE[PAGE.index("const ai = name =>"):PAGE.index("let view =")]


class AnalystTests(unittest.TestCase):
    def test_page_boundary(self):
        for label in ("MiniMax M4", "真实额度", "经 Mac mini", "残留个人信息", "不代表概率",
                      "含我自己的发言", "if (document.hidden) stopAnalysis()", "后台分析中，可能要一两分钟"):
            self.assertIn(label, PAGE)
        for forbidden in ("innerHTML", "localStorage", "sessionStorage", "startLive(", "app.data"):
            self.assertNotIn(forbidden, PANEL)

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js")
    def test_mock_session(self):
        before = """
        const assert = require("node:assert/strict");
        const app = {}, document = {hidden:false}, window = {addEventListener(){}};
        const renderTimeline = () => {};
        class Node {
          constructor(text=""){ this.textContent=text; this.children=[]; }
          append(...nodes){ this.children.push(...nodes); }
          replaceChildren(){ this.children=[]; }
          get childElementCount(){return this.children.length}
        }
        const elements = {}, byId = id => elements[id] ||= new Node();
        const el = (tag, css, text) => new Node(text);
        const seatName = String, fmtWhen = String, csrfToken = () => "csrf";
        let row = null, answer, calls = [];
        const game = () => row, canRecognize = () => !!row;
        const timers = new Set(), clearTimeout = fn => timers.delete(fn);
        const setTimeout = fn => {timers.add(fn); return fn};
        const tick = async () => {
          assert.equal(timers.size, 1);
          await [...timers][0]();
        };
        const settle = () => new Promise(resolve => setImmediate(resolve));
        const fetch = async (url, opts) => {
          assert.equal(url, "/notes/analysis/");
          assert.equal(opts.headers["X-CSRFToken"], "csrf");
          const payload = JSON.parse(opts.body);
          calls.push(payload);
          const reply = answer;
          return {ok:true, json:async () => reply};
        };
        """
        after = """
        (async () => {
          paintAnalysis();
          beginAnalysis(false);
          assert.equal(calls.length, 0);
          const base = {ok:true, demo:true, game_id:null, patterns:[], conflicts:[],
                        relations:[], players:[], references:{}};
          answer = {...base, token:"test"};
          beginAnalysis(true);
          beginAnalysis(true);
          await settle();
          assert.deepEqual(calls, [{op:"demo"}]);
          answer = {...base, status:"running", patterns:[{seats:[7],detail:"虚构同投",refs:["V1"]}],
                    references:{V1:{text:"<虚构>"}}};
          await tick();
          assert.match(JSON.stringify(ai("results")), /<虚构>/);
          answer = {...base, status:"ready", updated_ms:42,
                    players:[{seat:7, score:0, refs:[]},{seat:11,score:null,refs:[]}]};
          await tick();
          assert.equal(timers.size, 0);
          assert.equal(calls.at(-1).op, "disable");
          const rendered = JSON.stringify(ai("results"));
          assert.match(rendered, /第 1 名 · 0 分/);
          assert.doesNotMatch(rendered, /第 2 名/);
          stopAnalysis();
          row = {id:2};
          app.busy = true;
          paintAnalysis();
          beginAnalysis(false);
          assert.equal(analyst, null);
          app.busy = false;
          const real = {...base, demo:false, game_id:2};
          answer = {...real, token:"second"};
          ai("quick").onclick();
          ai("enable").onclick();
          await settle();
          assert.equal(calls.filter(c => c.op==="enable").length,1);
          assert.equal(ai("quick-stop").hidden,false);
          assert.deepEqual(calls.at(-1), {op:"enable", game_id:2, consent:true});
          const situation = {
            story:[{kind:"自述",detail:"自称女巫",refs:["S1"]}],
            positions:[{seat:7,view:"准备投3号",side:[6],trust:[1],doubt:[3],
              role:"女巫",change:"首轮保3后改口",question:"为何改口",refs:["S1"]}],
            links:[{kind:"单向质疑",detail:"7号 → 3号",refs:["S1"]}],
            gaps:[{detail:"投向不同",refs:["S1","V1"]}]
          };
          const snapshot = {...real,situation,updated_ms:42,
            references:{S1:{source:"speech",text:"原始转写"}, V1:{source:"vote",text:"7投4"}}};
          answer = {...snapshot, status:"ready"};
          await tick();
          assert.equal(ai("situation").hidden,false);
          const live = JSON.stringify(ai("live"));
          for (const value of ["自称女巫","站边6号","认好1号","怀疑3号","为何改口","单向质疑","言票差异","原始转写","7投4"])
            assert.ok(live.includes(value),value);
          answer = {...snapshot, status:"running", stale:true};
          await tick();
          assert.match(ai("stamp").textContent,/上版 42/);
          assert.match(JSON.stringify(ai("live")),/原始转写/);
          answer = {...real, status:"error", stale:true};
          await tick();
          assert.match(JSON.stringify(ai("results")), /有新证据/);
          assert.equal(ai("live").childElementCount,0);
          let finish;
          answer = new Promise(resolve => finish=resolve);
          ai("retry").onclick();
          assert.equal(calls.at(-1).op,"refresh");
          assert.equal(timers.size,0);
          ai("quick-stop").onclick();
          finish({...real, status:"ready", updated_ms:99});
          await settle();
          assert.equal(ai("results").childElementCount,0);
          assert.equal(ai("situation").hidden,true);
          assert.equal(ai("live").childElementCount,0);
          assert.equal(ai("quick-stop").hidden,true);
          assert.equal(timers.size,0);
          assert.deepEqual(calls.at(-1), {op:"disable", game_id:2, token:"second"});
        })().catch(error => {console.error(error); process.exitCode=1});
        """
        subprocess.run(["node"], input=before + PANEL + after, text=True, check=True, timeout=10)
