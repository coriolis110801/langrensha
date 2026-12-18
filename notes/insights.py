"""本机页面主动轮询的后台分析。凭证、快照和结果只在单进程内存中。"""

from contextlib import nullcontext
from dataclasses import dataclass, field
from hashlib import sha256
import json
import secrets
import threading
from time import monotonic

from notes import db, deduce, evidence, minimax, patterns, review, service

_INTERVAL = 15
_IDLE = 120
_PHASE = {"election": "警上", "day": "警下", "last_words": "遗言"}


def _demo_state():
    """完全独立的虚构输入，和本机对局无关。"""
    speeches = [
        dict(id=i, day=i, round=1, phase="day", seat=7, channel="game", end_ms=i, text=text)
        for i, text in enumerate(("我准备投3号。", "我昨天放逐投的是3号。"), 1)
    ]
    votes = [dict(day=d, kind="exile_vote", round=1, voter=v, target=t, tied=False)
             for d, v, t in ((1, 7, 9), (1, 11, 9), (1, 3, 7),
                             (2, 7, 3), (2, 11, 3), (2, 4, 11))]
    return dict(game=dict(id=1, my_seat=1), board=dict(name="奇迹商人", source="manual"),
                segments=speeches, votes=votes, claims=[])


def demo_snapshot():
    return evidence.snapshot(_demo_state())


def _expired():
    return db.ApiError("分析会话已失效，请重新开启", 409)


def _latest(conn, gid):
    game = db.latest_game(conn)
    if not game or game["id"] != gid or game["status"] == "stopped":
        raise _expired()
    return game


def _speaker_segments(segments, mine):
    # 同一轮的麦、游戏段共享天、轮、序号。先查座位，再过滤待复核段。
    def turn(row):
        return row["day"], row["round"], row["seq"]

    seats = {turn(s): s["seat"] for s in segments if s["channel"] == "game"}
    return [s for s in segments if seats.get(turn(s)) is not None
            and s["channel"] == ("mic" if seats[turn(s)] == mine else "game")]


def _read(gid):
    if gid is None:
        return _demo_state()
    # 不调用 service.state，避免续期采音心跳。摘要不需要生成发言档案。
    with db.lock:
        conn = db.connect()
        game = _latest(conn, gid)
        waiting = review.pending(gid)
        segments = db.list_segments(conn, gid)
        if db.single_channel(conn, gid):
            segments = _speaker_segments(segments, game["my_seat"])
        segments = [s for s in segments if s["id"] not in waiting]
        summary = service._summary(conn, gid, [], [])
    return dict(game=game, segments=segments, votes=summary["votes"],
                claims=summary["claims"], board=summary["board"])


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).digest()


class _Input:
    def __init__(self, gid):
        state = _read(gid)
        self.data = evidence.snapshot(state)
        self.key = _digest(self.data)
        self.hints = patterns.analyze(self.data)
        self.empty = not any(self.data[name] for name in ("speeches", "votes", "claims"))
        # 截断窗口移动不等于更正。只保存原行摘要，区分追加和修改、撤回。
        self.origins = {_digest(self.data["board"])}
        self.origins.update(_digest([r.get(k) for k in ("id", "day", "round", "phase", "channel", "seat", "text")])
                            for r in state["segments"] if r["end_ms"] is not None and r["text"])
        self.origins.update(_digest([r[k] for k in ("day", "kind", "round", "voter", "target", "tied")])
                            for r in state["votes"])
        self.origins.update(_digest([r["id"], r["claim"]])
                            for r in state["claims"] if not r["withdrawn"])

    def supports(self, previous):
        return self.key == previous.key or previous.origins <= self.origins


def _references(data):
    result = {}
    for row in data["speeches"]:
        phase = _PHASE.get(row["phase"], "发言")
        label = f"第{row['day']}天第{row['round']}轮 {phase} {row['seat']}号"
        result[row["ref"]] = dict(source="speech", text=f"{label} · {row['text']}")
    for row in data["votes"]:
        kind = "放逐票" if row["kind"] == "exile_vote" else "警长票"
        target = f"{row['target']}号" if row["target"] else "弃票"
        label = f"第{row['day']}天{kind}第{row['round']}轮"
        result[row["ref"]] = dict(source="vote", text=f"{label} · {row['voter']}号 → {target}")
    for row in data["claims"]:
        if row["kind"] == "role":
            text = f"自称{row['role']}"
        elif row["kind"] == "mirror":
            text = f"报第{row['night']}夜查验{row['target']}号为{row['role']}"
        else:
            text = (f"报第{row['night']}夜商人{row['merchant']}号给{row['lucky']}号"
                    f"{row['skill']}（{row['usage']}）")
            if "use_night" in row:
                text += f"第{row['use_night']}夜使用"
            if "target" in row:
                text += f" → {row['target']}号" + row.get("result", "")
        result[row["ref"]] = dict(source="claim", text=f"{row['speaker']}号{text}")
    return result


@dataclass
class _Session:
    gid: int | None
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    serial: threading.Lock = field(default_factory=threading.Lock)
    touched: float = field(default_factory=lambda: monotonic())
    attempted: bytes | None = None
    retry: bytes | None = None
    error: str = ""
    saved: tuple | None = None


def _response(session, status, current=None):
    body = dict(demo=session.gid is None, game_id=session.gid, status=status, error="",
                updated_ms=None, truncated=False, stale=False, players=[], conflicts=[],
                relations=[], patterns=[], references={})
    if current:
        body.update(patterns=current.hints, references=_references(current.data),
                    truncated=current.data["truncated"])
        if status == "error":
            body["error"] = session.error
        if session.saved:
            previous, report, stamp = session.saved
            body.update(report, updated_ms=stamp, stale=previous.key != current.key,
                        truncated=current.data["truncated"] or previous.data["truncated"])
            if body["stale"]:
                body["references"].update(_references(previous.data))
    return body


class Insights:
    def __init__(self):
        self._lock = threading.Lock()
        self._sessions = {}  # 真实和演示独立，分别只有一个有效凭证。
        self._active = None
        self._next = 0

    def _check(self, session):
        demo = session.gid is None
        if self._sessions.get(demo) is not session:
            raise _expired()
        if monotonic() - session.touched >= _IDLE:
            del self._sessions[demo]
            raise _expired()

    def _collect(self, session):
        with self._lock:
            self._check(session)
        try:
            return _Input(session.gid)
        except db.ApiError:
            with self._lock:
                if self._sessions.get(False) is session:
                    del self._sessions[False]
            raise

    def handle(self, payload):
        if not isinstance(payload, dict):
            raise db.ApiError("请求体须为 JSON 对象")
        op, gid = payload.get("op"), payload.get("game_id")
        if "game_id" in payload and (type(gid) is not int or not 1 <= gid < 2**63):
            raise db.ApiError("game_id 无效")
        if op in ("enable", "demo"):
            if op == "enable":
                if set(payload) != {"op", "game_id", "consent"} or payload.get("consent") is not True:
                    raise db.ApiError("请明确同意发送本局分析资料")
                with db.lock:
                    _latest(db.connect(), gid)
            elif set(payload) != {"op"}:
                raise db.ApiError("演示只使用内置虚构数据")
            session = _Session(gid)
            with self._lock:
                self._sessions[gid is None] = session
            return dict(_response(session, "idle"), token=session.token)

        token = payload.get("token")
        fields = {"op", "token"} if gid is None else {"op", "token", "game_id"}
        if op not in ("poll", "refresh", "disable") or set(payload) != fields or not isinstance(token, str):
            raise db.ApiError("分析请求参数无效")
        with self._lock:
            session = self._sessions.get(gid is None)
            if (not session or session.gid != gid or not token.isascii()
                    or not secrets.compare_digest(session.token, token)):
                raise _expired()
            self._check(session)
            if op == "disable":
                del self._sessions[gid is None]
                return _response(session, "disabled")
            session.touched = monotonic()

        # 同一凭证的取证串行。网关调用不占此锁，也不持数据库锁或动作锁。
        with session.serial:
            current = self._collect(session)
            with self._lock:
                self._check(session)
                if session.saved and not current.supports(session.saved[0]):
                    session.saved = None
                status = self._schedule(session, current, op == "refresh")
                return _response(session, status, current)

    def _schedule(self, session, current, refresh):
        if current.empty:
            return "empty"
        if self._active is session:
            return "running"
        if refresh:
            session.retry = current.key
        if session.attempted == current.key and session.retry != current.key:
            if session.error:
                return "error"
            if session.saved and session.saved[0].key == current.key:
                return "ready"
        if self._active is not None or monotonic() < self._next:
            return "waiting"
        self._active = session
        worker = threading.Thread(target=self._run, args=(session, current), daemon=True)
        try:
            worker.start()
        except RuntimeError:
            self._active = None
            session.attempted, session.retry = current.key, None
            session.error = "无法启动分析，请手动刷新"
            return "error"
        return "running"

    def _run(self, session, source):
        try:
            prompt = deduce.build_prompt(source.data, source.hints)
            with session.serial:
                current = self._collect(session)
                # 脱敏和计算摘要在锁外，期间可能已经结束或切局，发送前再核验。
                with (db.lock if session.gid is not None else nullcontext()), self._lock:
                    self._check(session)
                    if session.gid is not None:
                        _latest(db.connect(), session.gid)
                    if current.key != source.key:
                        return
                    session.attempted, session.retry, session.error = source.key, None, ""
                    self._next = monotonic() + _INTERVAL
            result = deduce.parse_result(minimax.infer(prompt), source.data)
            result["players"].sort(key=lambda r: (r["score"] is None, -(r["score"] or 0), r["seat"]))
            with session.serial:
                current = self._collect(session)
                with self._lock:
                    self._check(session)
                    if current.supports(source):
                        session.saved = source, result, db.now_ms()
        except db.ApiError:
            # 关闭、换局、重新授权、超时失效。不能写入新会话。
            pass
        except Exception as exc:
            message = "分析暂不可用，请手动刷新"
            if isinstance(exc, minimax.MiniMaxError):
                if "超时" in str(exc):
                    message = "分析请求超时，请手动刷新"
                elif "离线" in str(exc):
                    message = "分析服务离线，请稍后刷新"
            elif isinstance(exc, ValueError):
                message = "分析结果格式错误，请手动刷新"
            with self._lock:
                session.attempted, session.retry, session.error = source.key, None, message
        finally:
            with self._lock:
                self._active = None


manager = Insights()
