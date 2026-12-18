"""模板里的发言卡。仅内存 DOM、虚构片段和分析结果，无采集或网络。"""

from pathlib import Path
import shutil
import subprocess
import unittest


SCRIPT = (Path(__file__).parent / "templates/notes/index.html").read_text(encoding="utf-8")


def part(start, end):
    return SCRIPT[SCRIPT.index(start):SCRIPT.index(end, SCRIPT.index(start))]


CARDS = "".join([
    part("function pad(", "function fail("),
    part("function el(", "const form ="),
    part("function renderAnalysis(", "async function askAnalysis("),
    part("function renderPlayer(", "function syncExport("),
    part("function openEditor(", "function saveEdit("),
])

DOM = r"""
const assert = require("node:assert/strict");
class Element {
  constructor(tag) {
    this.tag = tag; this.children = []; this.dataset = {}; this.textContent = "";
    this.className = ""; this.open = false;
  }
  get all() {return this.children.flatMap(n => [n, ...n.all])}
  get full() {return this.textContent + this.children.map(n => n.full).join("")}
  get childElementCount() {return this.children.length}
  get details() {return this.all.filter(n => n.tag === "details")}
  append(...children) {this.children.push(...children)}
  appendChild(node) {this.append(node)}
  replaceChildren() {this.children = []}
  addEventListener(name, fn) {this[name] = fn}
  showModal() {this.open = true}
  querySelectorAll(selector) {
    if (selector === "[data-start]") return this.all.filter(n => n.dataset.start);
    return this.details.filter(n => n.dataset.detail && (!selector.includes("[open]") || n.open));
  }
}
const root = new Element("div"), elements = {timeline:root}, tabs = [];
const document = {
  createElement: tag => new Element(tag), getElementById: id => elements[id] ||= new Element("div"),
  querySelectorAll: selector => root.querySelectorAll(selector)
};
const ai = name => byId("analysis-" + name), renderSituation = () => {};
const app = {filter:"all", data:{
  game:{id:10, my_seat:4, status:"live"}, segments:[],
  players:Array.from({length:12}, (_, i) => ({seat:i+1, cast:[], received:[], speeches:[]}))
}};
let view = "timeline", playerSeat = 4, analyst = {gid:10};
const game = () => app.data.game;
const seg = (id, start, end, text, extras={}) => ({
  id, seat:4, day:1, round:1, phase:"day", channel:"game", seq:id, text, note:"",
  start_ms:start, end_ms:end, duration_ms:end == null ? null : end-start, ...extras
});
const cards = () => root.all.filter(n => n.className.includes("speech"));
const main = (i, css) => cards()[i].children.find(n => n.className === css)?.full;
const edits = i => cards()[i].all.filter(n => n.tag === "button");
"""


@unittest.skipUnless(shutil.which("node"), "需要 Node.js")
class CardsTests(unittest.TestCase):
    def run_js(self, script):
        subprocess.run(["node"], input=DOM + CARDS + script, text=True, check=True, timeout=10)

    def test_order_filter_sources_expansion_and_edit(self):
        self.run_js(r"""
        app.data.segments = [
          seg(4, 8000, 9500, "第二段", {note:"补记"}),
          seg(2, 1000, 4000, "麦稿", {seq:1, channel:"mic", note:"首段",
            originals:[{asr:"paraformer", text:"原稿", review:{accepted:true, text:"复核稿"}}]}),
          seg(1, 1000, 4000, "游戏回声", {note:"回声手记"}),
          seg(3, 3000, 5000, "重叠段"),
          seg(5, 2500, 3000, "别人的话", {seat:5}),
          seg(6, 9600, 10000, "遗言", {phase:"last_words"}),
          seg(7, 11000, 12000, "下一轮", {round:2}),
          seg(8, 12000, 13000, "下一天", {day:2}),
          seg(9, 14000, 15000, "待认领甲", {seat:0}),
          seg(10, 16000, 17000, "待认领乙", {seat:0})
        ];
        app.data.players[3].speeches = [seg(1, 6000, 6500, "", {channel:"observation"})];
        renderTimeline();
        assert.deepEqual(cards().map((_,i) => main(i,"final")),
          ["麦稿\n重叠段\n第二段","别人的话","遗言","下一轮","下一天","待认领甲","待认领乙"]);
        assert.match(main(0,"times"), /0:01.000.*0:09.500.*6.0 秒/);
        assert.match(main(0,"hand"), /首段\n回声手记\n补记/);
        assert.match(cards()[0].full, /Paraformer · 原稿.*MiniMax ASR · 复核采用 · 复核稿.*游戏回声/s);
        assert.equal(edits(0).length,4);
        assert.deepEqual(cards()[0].details.map(d => d.open),[false,false]);
        for (const d of cards()[0].details) d.open = true;
        edits(0)[0].click();
        assert.equal(byId("edit-seat").disabled,true);
        assert.deepEqual(readEditFields(),{game_id:10, segment_id:2, text:"麦稿", note:"首段"});
        edits(0).at(-1).click();
        byId("edit-text").value = "手工校正";
        assert.deepEqual(readEditFields(),{game_id:10, segment_id:4, text:"手工校正", note:"补记", seat:4});
        app.data.segments[0].text = "手工校正";
        renderTimeline();
        assert.deepEqual(cards()[0].details.map(d => d.open),[true,true]);
        assert.match(main(0,"final"),/手工校正/);
        app.filter = "5";
        renderTimeline();
        assert.equal(cards().length,1);
        assert.equal(main(0,"final"),"别人的话");
        view = "players";
        renderTimeline();
        assert.equal(cards().length,4);
        assert.match(cards()[0].full,/复核稿/);
        assert.equal(main(0,"final"),"麦稿\n重叠段\n手工校正");
        """)

    def test_live_timing_and_observation(self):
        self.run_js(r"""
        const start = 1800000000000;
        let now = start + 9000;
        Date.now = () => now;
        app.data.segments = [seg(1,start,start+2000,"前段",{seat:6}),
          seg(2,start+6000,null,"",{seat:6}),seg(3,start+6000,null,"",{channel:"mic"})];
        app.data.players[7].speeches = [seg(1,start+7000,null,"",{seat:8,channel:"observation",duration_ms:1250})];
        renderTimeline();
        assert.equal(cards().length,2);
        assert.match(main(0,"times"),/进行中.*5.0 秒/);
        assert.equal(edits(0).length,1);
        assert.match(cards()[1].full,/仅观察，无音频.*1.3 秒/);
        assert.equal(edits(1).length,0);
        now += 2000;
        tick();
        assert.match(main(0,"times"),/7.0 秒/);
        assert.match(main(1,"times"),/1.3 秒/);
        """)

    def test_opinion_requires_this_turn_and_unchanged_evidence(self):
        self.run_js(r"""
        app.data.segments = [seg(1,0,10,"甲"),seg(2,30,40,"乙",{round:2})];
        const answer = refs => renderAnalysis(analyst,{
          updated_ms:1, patterns:[], conflicts:[], relations:[], players:[],
          situation:{positions:[{seat:4, view:"站边七号", refs}]},
          references:{S1:{source:"speech",text:"第1天第1轮 警下 4号 · 甲"},
                      S2:{source:"speech",text:"第1天第2轮 警下 4号 · 乙"}}
        });
        answer(["S1","S2"]);
        assert.doesNotMatch(root.full,/站边七号/);
        answer(["S1"]);
        assert.match(main(0,"view"),/站边七号/);
        assert.equal(main(1,"view"),undefined);
        cards()[0].details[0].open = true;
        app.data.segments[0].text = "丙";
        renderTimeline();
        assert.doesNotMatch(root.full,/站边七号/);
        app.data.segments[0].text = "甲";
        game().id = 11;
        renderTimeline();
        assert.doesNotMatch(root.full,/站边七号/);
        assert.equal(cards()[0].details[0].open,false);
        """)
