"""天轮和发言观察。由调用方持锁并管理数据库事务，不读取设备。"""

from dataclasses import dataclass, replace

from notes import archive

VOTE = {"election": "sheriff_vote", "day": "exile_vote"}
SPEECH = {*VOTE, "last_words"}
PHASES = {*SPEECH, *VOTE.values(), "voting", "night", "waiting"}
STALE_MS = 5000


@dataclass(frozen=True)
class Context:
    day: int
    round: int
    phase: str | None
    known: bool
    # 记录本轮明确的发言种类，或紧随它的同类投票。等待横幅不改变此依据。
    source: str | None

    @classmethod
    def current(cls, game):
        return cls(game["day"], game["round"], game["phase"],
                   bool(game["day_known"]), game["round_source"])

    def advance(self, day=None, phase=None, *, speaking=False):
        if day is not None and day < self.day:
            return self
        ctx = self
        if day is not None:
            if day > self.day:
                keep = not self.known and speaking and self.phase in SPEECH
                ctx = Context(day, 1, self.phase if keep else None, True,
                              self.phase if keep and self.phase in VOTE else None)
            else:
                ctx = replace(self, known=True)
        if not phase:
            return ctx
        source, number = ctx.source, ctx.round
        if phase == "voting":
            phase = VOTE.get(source, source if source in VOTE.values() else "voting")
        if phase in VOTE:
            if source == VOTE[phase]:
                number += 1
            elif phase == "day" and source in ("election", "sheriff_vote"):
                number = 1
            source = phase
        elif phase in VOTE.values():
            if source not in (phase, None) and VOTE.get(source) != phase:
                number = 1
            source = phase if source == phase or VOTE.get(source) == phase else None
        elif phase in ("night", "last_words"):
            source = None
        return replace(ctx, phase=phase, round=number, source=source)


def install(conn):
    for table, fields in (
        ("games", {"phase": "TEXT", "round_source": "TEXT", "day_known": "INTEGER NOT NULL DEFAULT 1"}),
        ("segments", {"phase": "TEXT"}),
    ):
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, definition in fields.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY, game_id INTEGER NOT NULL, day INTEGER NOT NULL,
            "round" INTEGER NOT NULL, phase TEXT NOT NULL, seat INTEGER NOT NULL,
            start_ms INTEGER NOT NULL, last_ms INTEGER NOT NULL, end_ms INTEGER
        )""")
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS current_observation
                    ON observations(game_id) WHERE end_ms IS NULL""")


def boundaries(conn, gid):
    """首次校正天数只移动开启本次号码识别后创建的行。"""
    return {table: conn.execute(f"SELECT COALESCE(MAX(id),0) FROM {table} WHERE game_id=?",
                                (gid,)).fetchone()[0] for table in ("observations", "segments")}


def correct_day(conn, gid, day, limits):
    for table, after_id in limits.items():
        conn.execute(f'UPDATE {table} SET day=? WHERE game_id=? AND day=1 AND id>?',
                     (day, gid, after_id))


def close(conn, gid, now=None):
    # 异常中断或很久未观测时，不能把离开后的时间算作发言。
    conn.execute("""
        UPDATE observations SET end_ms=CASE WHEN ? BETWEEN last_ms AND last_ms+? THEN ?
                                            ELSE last_ms END
        WHERE game_id=? AND end_ms IS NULL""", (now, STALE_MS, now, gid))


def observe(conn, gid, ctx, seat, now):
    row = conn.execute("SELECT * FROM observations WHERE game_id=? AND end_ms IS NULL",
                       (gid,)).fetchone()
    if row:
        if ((row["day"], row["round"], row["phase"], row["seat"]) ==
                (ctx.day, ctx.round, ctx.phase, seat) and now - row["last_ms"] <= STALE_MS):
            conn.execute("UPDATE observations SET last_ms=MAX(?, last_ms) WHERE id=?", (now, row["id"]))
            return
        close(conn, gid, now)
    if seat is not None and ctx.phase in SPEECH:
        conn.execute("""INSERT INTO observations(game_id, day, "round", phase, seat, start_ms, last_ms)
                        VALUES (?,?,?,?,?,?,?)""", (gid, ctx.day, ctx.round, ctx.phase, seat, now, now))


def events(conn, gid, now):
    conn.execute("""UPDATE observations SET end_ms=last_ms
                    WHERE game_id=? AND end_ms IS NULL AND last_ms<?""", (gid, now - STALE_MS))
    return [dict(row) for row in conn.execute("""
        SELECT id, day, "round", phase, seat, start_ms, end_ms,
               COALESCE(end_ms,last_ms)-start_ms AS duration_ms
        FROM observations WHERE game_id=? ORDER BY id""", (gid,))]


def save_ballots(conn, game_id, ballots, context):
    """调用方已校验会话并持有同一写事务，不能在此提交。"""
    archive.save_ballots(conn, game_id, ballots, context)
