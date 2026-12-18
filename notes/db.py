"""独立 sqlite。调用方须持有 lock，再包 transaction。"""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from notes import archive, boards, timeline

ROOT = Path(__file__).resolve().parents[1]
CRASH_ERROR = "采集已中断，已保留落库文字"

lock = threading.Lock()
interims = {}

_conn = None
_recovered = False


class ApiError(Exception):
    def __init__(self, message, status=400, store=True):
        super().__init__(message)
        self.message = message
        self.status = status
        self.store = store


def now_ms():
    return int(time.time() * 1000)


def db_path():
    raw = os.environ.get("NOTES_DB")
    if raw:
        return Path(raw)
    return ROOT / ".notes" / "history.sqlite3"


def connect():
    global _conn, _recovered
    if _conn is None:
        path = db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=3000")
        _schema(conn)
        _conn = conn
        if not _recovered:
            recover(conn)
            _recovered = True
    return _conn


def reset():
    global _conn, _recovered
    with lock:
        if _conn is not None:
            _conn.close()
            _conn = None
        _recovered = False
        interims.clear()


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def recover(conn):
    """进程再起：未闭合空 mic 删除，其余补启动时刻，live 改为 paused。"""
    now = now_ms()
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = conn.execute(
            "SELECT id, channel, text, note, start_ms FROM segments WHERE end_ms IS NULL"
        ).fetchall()
        for row in rows:
            if row["channel"] == "mic" and not (row["text"] or row["note"]):
                conn.execute("DELETE FROM segments WHERE id=?", (row["id"],))
                continue
            duration = max(0, now - row["start_ms"])
            conn.execute(
                "UPDATE segments SET end_ms=?, duration_ms=? WHERE id=?",
                (now, duration, row["id"]),
            )
        conn.execute(
            "UPDATE games SET status='paused', error=? WHERE status='live'",
            (CRASH_ERROR,),
        )
        conn.execute("UPDATE observations SET end_ms=last_ms WHERE end_ms IS NULL")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _schema(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            my_seat INTEGER NOT NULL,
            day INTEGER NOT NULL,
            "round" INTEGER NOT NULL,
            status TEXT NOT NULL,
            selected_seat INTEGER,
            consent INTEGER NOT NULL DEFAULT 0,
            mode TEXT,
            created_ms INTEGER NOT NULL,
            error TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS segments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            day INTEGER NOT NULL,
            "round" INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            channel TEXT NOT NULL,
            seat INTEGER NOT NULL,
            start_ms INTEGER NOT NULL,
            end_ms INTEGER,
            duration_ms INTEGER,
            text TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL,
            op TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            status_code INTEGER NOT NULL,
            response TEXT NOT NULL,
            UNIQUE (request_id, op)
        )
        """
    )
    timeline.install(conn)
    archive.install(conn)
    boards.install(conn)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS claim_versions (
            game_id INTEGER NOT NULL, board TEXT NOT NULL, id INTEGER NOT NULL, rev INTEGER NOT NULL,
            created_ms INTEGER NOT NULL, changed_ms INTEGER NOT NULL,
            withdrawn INTEGER NOT NULL, claim TEXT NOT NULL,
            PRIMARY KEY(game_id, board, id, rev), UNIQUE(id, rev)
        )""")


def _game(row):
    if row is None:
        return None
    data = dict(row)
    data["consent"] = bool(data["consent"])
    return data


def _seg(row):
    return dict(row) if row is not None else None


_GAME_COLS = (
    'id, my_seat, day, "round", status, selected_seat, consent, mode, created_ms, error, phase, day_known, round_source'
)


def get_game(conn, game_id):
    row = conn.execute(
        f"SELECT {_GAME_COLS} FROM games WHERE id=?",
        (game_id,),
    ).fetchone()
    return _game(row)


def latest_game(conn):
    row = conn.execute(
        f"SELECT {_GAME_COLS} FROM games ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return _game(row)


def all_games(conn):
    rows = conn.execute(
        'SELECT id, my_seat, day, "round", status, mode, created_ms '
        "FROM games ORDER BY id DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def any_live(conn):
    return conn.execute("SELECT 1 FROM games WHERE status='live' LIMIT 1").fetchone() is not None


def other_live(conn, game_id):
    return (
        conn.execute(
            "SELECT 1 FROM games WHERE status='live' AND id!=? LIMIT 1",
            (game_id,),
        ).fetchone()
        is not None
    )


def insert_game(conn, my_seat, created_ms):
    cur = conn.execute(
        'INSERT INTO games (my_seat, day, "round", status, selected_seat, consent, mode, created_ms, error, day_known) '
        "VALUES (?,?,?,?,?,?,?,?,?,0)",
        (my_seat, 1, 1, "idle", None, 0, None, created_ms, ""),
    )
    return cur.lastrowid


def set_error(conn, game_id, message):
    conn.execute("UPDATE games SET error=? WHERE id=?", (message, game_id))


def mark_single_channel(conn, game_id):
    # 只记新局的取证规则，不保存任何发送授权。关复核或重启后也不能把回声补送。
    conn.execute("CREATE TABLE IF NOT EXISTS single_channel_games (game_id INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO single_channel_games VALUES (?)", (game_id,))


def single_channel(conn, game_id):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='single_channel_games'").fetchone():
        return False
    return conn.execute("SELECT 1 FROM single_channel_games WHERE game_id=?", (game_id,)).fetchone() is not None


def list_segments(conn, game_id):
    rows = conn.execute(
        """
        SELECT id, day, "round", seq, channel, seat, start_ms, end_ms, duration_ms, text, note, phase
        FROM segments
        WHERE game_id=?
        ORDER BY day, "round", seq,
                 CASE channel WHEN 'game' THEN 0 WHEN 'mic' THEN 1 ELSE 2 END,
                 id
        """,
        (game_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def get_segment(conn, segment_id):
    row = conn.execute(
        """
        SELECT id, game_id, day, "round", seq, channel, seat, start_ms, end_ms,
               duration_ms, text, note, phase
        FROM segments WHERE id=?
        """,
        (segment_id,),
    ).fetchone()
    return _seg(row)


def open_turn(conn, game, start_ms):
    row = conn.execute(
        'SELECT COALESCE(MAX(seq), 0) + 1 AS n FROM segments WHERE game_id=? AND day=? AND "round"=?',
        (game["id"], game["day"], game["round"]),
    ).fetchone()
    seq = row["n"]
    conn.execute(
        """
        INSERT INTO segments (
            game_id, day, "round", seq, channel, seat, start_ms, end_ms, duration_ms, text, note, phase
        ) VALUES (?,?,?,?,?,?,?,NULL,NULL,'','',?)
        """,
        (game["id"], game["day"], game["round"], seq, "mic", game["my_seat"], start_ms, game["phase"]),
    )
    if game["selected_seat"] is not None:
        conn.execute(
            """
            INSERT INTO segments (
                game_id, day, "round", seq, channel, seat, start_ms, end_ms, duration_ms, text, note, phase
            ) VALUES (?,?,?,?,?,?,?,NULL,NULL,'','',?)
            """,
            (
                game["id"],
                game["day"],
                game["round"],
                seq,
                "game",
                game["selected_seat"],
                start_ms, game["phase"],
            ),
        )
    interims[game["id"]] = {"mic": "", "game": ""}


def close_open(conn, game_id, end_ms, *, interrupted=True):
    if interrupted:
        timeline.close(conn, game_id)
    rows = conn.execute(
        "SELECT id, channel, text, note, start_ms FROM segments WHERE game_id=? AND end_ms IS NULL",
        (game_id,),
    ).fetchall()
    for row in rows:
        if row["channel"] == "mic" and not (row["text"] or row["note"]):
            conn.execute("DELETE FROM segments WHERE id=?", (row["id"],))
            continue
        conn.execute(
            "UPDATE segments SET end_ms=?, duration_ms=? WHERE id=?",
            (end_ms, max(0, end_ms - row["start_ms"]), row["id"]),
        )


def append_final(conn, game_id, source, text, *, original=None):
    if not text:
        return
    row = conn.execute(
        """
        SELECT id, text FROM segments
        WHERE game_id=? AND channel=? AND end_ms IS NULL
        ORDER BY id DESC LIMIT 1
        """,
        (game_id, source),
    ).fetchone()
    if row is None:
        return
    merged = f"{row['text']}\n{text}" if row["text"] else text
    conn.execute("UPDATE segments SET text=? WHERE id=?", (merged, row["id"]))

    if original:
        # 第一次收到新实时终稿才创建。旧段和手改稿不回填。
        conn.execute("""CREATE TABLE IF NOT EXISTS asr_originals (
            id INTEGER PRIMARY KEY, segment_id INTEGER NOT NULL,
            backend TEXT NOT NULL, raw_text TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS asr_by_segment ON asr_originals(segment_id)")
        added = conn.execute("INSERT INTO asr_originals(segment_id, backend, raw_text) VALUES (?, ?, ?)",
                             (row["id"], *original))
        return row["id"], added.lastrowid


def originals(conn, game_id):
    """仅供本地时间线核对。分析、导出与普通段查询不关联原文表。"""
    result = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='asr_originals'").fetchone():
        reviews = {}
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='asr_reviews'").fetchone():
            reviews = {r["original_id"]: dict(text=r["raw_text"], accepted=bool(r["accepted"]))
                       for r in conn.execute("""
                           SELECT r.* FROM asr_reviews r JOIN asr_originals o ON o.id=r.original_id
                           JOIN segments s ON s.id=o.segment_id WHERE s.game_id=?""", (game_id,))}
        for row in conn.execute("""
            SELECT o.id, o.segment_id, o.backend, o.raw_text FROM segments AS s
            JOIN asr_originals AS o ON o.segment_id=s.id WHERE s.game_id=? ORDER BY o.id
        """, (game_id,)):
            item = dict(asr=row["backend"], text=row["raw_text"])
            if row["id"] in reviews:
                item["review"] = reviews[row["id"]]
            result.setdefault(row["segment_id"], []).append(item)
    return result


def find_action(conn, request_id, op):
    row = conn.execute(
        """
        SELECT request_id, op, payload_hash, status_code, response
        FROM actions WHERE request_id=? AND op=?
        """,
        (request_id, op),
    ).fetchone()
    return dict(row) if row is not None else None


def insert_action(conn, request_id, op, payload_hash, status_code, response):
    conn.execute(
        """
        INSERT INTO actions (request_id, op, payload_hash, status_code, response)
        VALUES (?,?,?,?,?)
        """,
        (request_id, op, payload_hash, status_code, response),
    )
