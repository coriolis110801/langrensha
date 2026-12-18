"""每局只记已确认的板名。配置用于笔记提示，不给座位分配身份。"""

_RULES = {
    "镜隐迷踪": {
        "roles": {"平民": 4, "魔镜少女": 1, "女巫": 1, "猎人": 1, "守卫": 1,
                  "普通狼人": 3, "觉醒隐狼": 1},
        "tips": ["魔镜少女查验具体身份。",
                 "验出神职或平民仍可能是模仿后的觉醒隐狼，不能直接认好。"],
    },
    "奇迹商人": {
        "roles": {"平民": 4, "预言家": 1, "女巫": 1, "守卫": 1, "奇迹商人": 1,
                  "普通狼人": 3, "狼王": 1},
        "tips": ["本板无猎人。",
                 "奇迹商人整局只能给一人一次查验、毒药或守护，幸运儿可以保留技能。",
                 "自称商人和幸运儿的两人互相作证，不能据此坐实身份。"],
    },
}


def install(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS game_boards (
            game_id INTEGER PRIMARY KEY, name TEXT, source TEXT NOT NULL
        )""")


def get(conn, gid):
    row = conn.execute("SELECT name, source FROM game_boards WHERE game_id=?", (gid,)).fetchone()
    name, source = row if row else (None, "unknown")
    rules = _RULES.get(name, {})
    return {"name": name, "source": source,
            "roles": dict(rules.get("roles", {})), "tips": list(rules.get("tips", []))}


def set_manual(conn, gid, name):
    if name is None:
        conn.execute("DELETE FROM game_boards WHERE game_id=?", (gid,))
    elif isinstance(name, str) and name in _RULES:
        conn.execute("""
            INSERT INTO game_boards(game_id,name,source) VALUES (?,?,'manual')
            ON CONFLICT(game_id) DO UPDATE SET name=excluded.name, source='manual'""", (gid, name))
    else:
        raise ValueError("板名须为镜隐迷踪、奇迹商人或 null")


def confirm(conn, gid, reading):
    """只补未确认的局，旧画面不能覆盖手改。"""
    if reading == "unsupported":
        name, source = None, "unsupported"
    elif reading in _RULES:
        name, source = reading, "auto"
    else:
        return
    conn.execute("""
        INSERT INTO game_boards(game_id,name,source) VALUES (?,?,?)
        ON CONFLICT(game_id) DO NOTHING""", (gid, name, source))
