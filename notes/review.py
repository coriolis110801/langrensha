"""本局 ASR 复核。除网络调用外，授权、待处理行和稿件更新都在 db.lock 内。"""

from collections import deque
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re
import secrets
import threading
from time import monotonic

from notes import asr_remote, db
from notes.speech import _TERMS, correct_speech

_scope = None
_LEASE = 15
_PROTECTED = re.compile(r"[0-9０-９零〇一二两三四五六七八九十百]+|不|没|无|未|别|非|否|莫|勿|禁|"
                        + "|".join(map(re.escape, _TERMS)))


def _accept(local, cloud):
    def clean(text):
        return re.sub(r"[\s，。！？、,.!?：:；;]", "", text)

    a, b = clean(local), clean(cloud)
    if not a or not b or max(len(a), len(b)) > 512:
        return False
    # 不猜中阿数字映射。数字、否定词或其位置变化均交给本人核对。
    def protected(text):
        return [(m.start(), m.group()) for m in _PROTECTED.finditer(text)]
    return (protected(a) == protected(b)
            and SequenceMatcher(None, a, b, autojunk=False).ratio() >= .8)


@dataclass(frozen=True)
class _Job:
    segment: int
    line: int
    seat: int
    source: str
    pcm: bytes = field(repr=False)


def issue(gid):
    global _scope
    stop()
    _scope = _Review(gid)
    return _scope.token


def stop(gid=None):
    global _scope
    if _scope and (gid is None or _scope.gid == gid):
        _scope.queue.clear()
        _scope.pending.clear()
        if _scope.session and _scope.session.engine:
            _scope.session.engine.review_audio = False
        _scope = None


def _current(gid):
    if _scope and monotonic() - _scope.last > _LEASE:
        stop()
    return _scope if _scope and _scope.gid == gid else None


def _matches(scope, token):
    return isinstance(token, str) and token.isascii() and secrets.compare_digest(scope.token, token)


def activate(session, token):
    scope = _current(session.game_id)
    if not scope:
        return
    if session.mode != "live" or scope.session or not _matches(scope, token):
        stop(session.game_id)
        return
    scope.session = session
    scope.last = monotonic()
    scope.status = "active"
    if session.engine:
        session.engine.review_audio = True


def status(gid, token):
    scope = _current(gid)
    if scope:
        if _matches(scope, token):
            scope.last = monotonic()
        return dict(status=scope.status, pending=len(scope.pending))


def pending(gid):
    scope = _current(gid)
    return set(scope.pending.values()) if scope else set()


def edited(gid, segment):
    scope = _current(gid)
    if scope:
        scope.pending = {k: v for k, v in scope.pending.items() if v != segment}
        scope.queue = deque(job for job in scope.queue if job.segment != segment)


def enqueue(session, game, source, ids, pcm):
    scope = _current(session.game_id)
    seat = game["selected_seat"]
    if (not scope or scope.session is not session or session.stop.is_set() or not ids or not seat
            or source != ("mic" if seat == game["my_seat"] else "game") or not asr_remote.audible(pcm)):
        return
    if len(scope.queue) >= 4:
        scope.status = "local"
        return
    segment, line = ids
    if line in scope.pending:
        return
    scope.pending[line] = segment
    scope.queue.append(_Job(segment, line, seat, source, pcm))
    if not scope.running:
        scope.running = True
        try:
            threading.Thread(target=scope.run, name="notes-asr-review", daemon=True).start()
        except RuntimeError:
            stop(scope.gid)


class _Review:
    def __init__(self, gid):
        self.gid = gid
        self.token = secrets.token_urlsafe(24)
        self.last = monotonic()
        self.session = None
        self.status = "waiting"
        self.pending = {}
        self.queue = deque()
        self.running = False

    def _valid(self, job):
        if (_current(self.gid) is not self or self.pending.get(job.line) != job.segment
                or self.session.stop.is_set()):
            return False
        conn = db.connect()
        game = db.latest_game(conn)
        row = db.get_segment(conn, job.segment)
        return (game and game["id"] == self.gid and game["status"] == "live" and row
                and row["game_id"] == self.gid and row["seat"] == job.seat and row["channel"] == job.source)

    def run(self):
        while True:
            with db.lock:
                if not self.queue:
                    self.running = False
                    return
                job = self.queue.popleft()

            def permitted():
                with db.lock:
                    return self._valid(job)

            try:
                raw = asr_remote.transcribe(job.pcm, permitted=permitted) if permitted() else ""
                with db.lock:
                    if self._valid(job):
                        self.status = self._apply(job, raw) if raw else "local"
            except Exception:
                with db.lock:
                    self.status = "local"
            finally:
                with db.lock:
                    self.pending.pop(job.line, None)

    @staticmethod
    def _apply(job, raw):
        conn = db.connect()
        with db.transaction(conn):
            conn.execute("""CREATE TABLE IF NOT EXISTS asr_reviews (
                original_id INTEGER PRIMARY KEY, raw_text TEXT NOT NULL, accepted INTEGER NOT NULL)""")
            rows = conn.execute("""
                SELECT o.id, o.raw_text, r.raw_text AS cloud, r.accepted
                FROM asr_originals o LEFT JOIN asr_reviews r ON r.original_id=o.id
                WHERE o.segment_id=? ORDER BY o.id
            """, (job.segment,)).fetchall()
            lines = {r["id"]: correct_speech(r["cloud"] if r["accepted"] else r["raw_text"]) for r in rows}
            if (job.line not in lines or db.get_segment(conn, job.segment)["text"] != "\n".join(lines.values())
                    or any(r["id"] == job.line and r["cloud"] is not None for r in rows)):
                return "local"
            cloud = correct_speech(raw)
            accepted = _accept(lines[job.line], cloud)
            conn.execute("INSERT INTO asr_reviews VALUES (?, ?, ?)", (job.line, raw, accepted))
            if accepted:
                lines[job.line] = cloud
                conn.execute("UPDATE segments SET text=? WHERE id=?", ("\n".join(lines.values()), job.segment))
            return "reviewed" if accepted else "check"
