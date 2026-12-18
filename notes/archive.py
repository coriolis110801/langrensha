"""单局投票和玩家档案。调用方持有锁，写入沿用调用方的事务。"""

from collections import defaultdict
from datetime import datetime, timezone
import json
from zoneinfo import ZoneInfo

from notes.ballots import Ballot


KINDS = {"sheriff_vote": "警长票", "exile_vote": "放逐票"}
_PRIORITY = {"announcement": 1, "overview": 2, "manual": 3}
_PHASES = {**KINDS, "day": "警下", "election": "警上", "last_words": "遗言",
           "voting": "投票", "night": "夜间", "waiting": "等待"}


def install(conn):
    # null 目标保留手工清除的意图，回看不能自动填回。hint_id 只标识借助当前横幅归属的公告。
    conn.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            game_id INTEGER NOT NULL, day INTEGER NOT NULL, kind TEXT NOT NULL,
            "round" INTEGER NOT NULL, voter INTEGER NOT NULL, target INTEGER,
            source TEXT NOT NULL, hint_id INTEGER,
            PRIMARY KEY(game_id,day,kind,"round",voter)
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS vote_rounds (
            game_id INTEGER NOT NULL, day INTEGER NOT NULL, kind TEXT NOT NULL,
            "round" INTEGER NOT NULL, tied INTEGER NOT NULL, manual INTEGER NOT NULL,
            PRIMARY KEY(game_id,day,kind,"round")
        )""")
    # 待核对表内缺失的天、轮编码为 0，使唯一键也能约束未知值。
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ballot_checks (
            id INTEGER PRIMARY KEY, game_id INTEGER NOT NULL, day INTEGER NOT NULL,
            kind TEXT NOT NULL, "round" INTEGER NOT NULL, pairs TEXT NOT NULL,
            source TEXT NOT NULL, tied INTEGER NOT NULL, reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending', seen_day INTEGER,
            UNIQUE(game_id,day,kind,"round",pairs,source)
        )""")


def _positive(value):
    return type(value) is int and 1 <= value <= 2**31 - 1


def _valid_key(day, kind, number):
    return (_positive(day) and _positive(number) and isinstance(kind, str)
            and kind in KINDS and (kind != "sheriff_vote" or day == 1))


def _vote_pair(voter, target):
    return type(voter) is int and 1 <= voter <= 12 and type(target) is int and 0 <= target <= 12


def _queue(conn, gid, ballot, reason, seen_day=None):
    pairs = json.dumps(sorted(set(ballot.votes)), separators=(",", ":"))
    key = (gid, ballot.day or 0, ballot.kind, ballot.round or 0, pairs, ballot.source)
    conn.execute("""
        INSERT INTO ballot_checks(game_id,day,kind,"round",pairs,source,tied,reason,seen_day)
        VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""", (*key, ballot.tied, reason, seen_day))
    return conn.execute("""
        SELECT id,status,seen_day FROM ballot_checks
        WHERE game_id=? AND day=? AND kind=? AND "round"=? AND pairs=? AND source=?""", key).fetchone()


def _tie(conn, key, tied, manual=False):
    # 未读到平票不是取消平票的证据。人工可明确设置或取消。
    if tied or manual:
        conn.execute("""
            INSERT INTO vote_rounds VALUES (?,?,?,?,?,?)
            ON CONFLICT DO UPDATE SET tied=excluded.tied,manual=excluded.manual
            WHERE excluded.manual OR NOT vote_rounds.manual""", (*key, tied, manual))


def _existing(conn, key, voter):
    return conn.execute("""
        SELECT target,source,hint_id FROM votes
        WHERE game_id=? AND day=? AND kind=? AND "round"=? AND voter=?""", (*key, voter)).fetchone()


def _write(conn, key, voter, target, source, hint_id=None):
    conn.execute("""
        INSERT INTO votes VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT DO UPDATE SET target=excluded.target,source=excluded.source,
                                  hint_id=excluded.hint_id""", (*key, voter, target, source, hint_id))


def _merge(conn, gid, ballot, day, hint_id=None):
    key = (gid, day, ballot.kind, ballot.round)
    conflicts = defaultdict(list)
    for voter, target in set(ballot.votes):
        old = _existing(conn, key, voter)
        if old:
            old_priority = 0 if old["hint_id"] else _PRIORITY[old["source"]]
            priority = 0 if hint_id else _PRIORITY[ballot.source]
            if old_priority >= priority:
                if old["target"] != target:
                    conflicts[ballot.source].append((voter, target))
                continue
            if old["target"] != target:
                conflicts[old["source"]].append((voter, old["target"]))
        _write(conn, key, voter, target, ballot.source, hint_id)
    for source, pairs in conflicts.items():
        conflict = Ballot(ballot.kind, day, ballot.round, tuple(pairs), source, ballot.tied)
        _queue(conn, gid, conflict, "投票目标冲突")
    _tie(conn, key, ballot.tied)


def _groups(conn, gid, kind, number):
    groups = defaultdict(set)
    for row in conn.execute("""
            SELECT day,voter,target FROM votes
            WHERE game_id=? AND kind=? AND "round"=? AND hint_id IS NULL AND target IS NOT NULL""",
                            (gid, kind, number)):
        groups[row["day"]].add((row["voter"], row["target"]))
    return groups


def _reconcile(conn, gid):
    # 同一天同一轮完整覆盖才可消除重复。没有轮次的票组须由人确认。
    groups = {}
    checks = conn.execute("""
        SELECT * FROM ballot_checks WHERE game_id=? AND status IN ('pending','inferred')
        AND "round">0""", (gid,)).fetchall()
    for row in checks:
        key = row["kind"], row["round"]
        if key not in groups:
            groups[key] = _groups(conn, gid, *key)
        pairs = set(map(tuple, json.loads(row["pairs"])))
        if any((not row["day"] or row["day"] == day) and pairs <= votes
               for day, votes in groups[key].items()):
            conn.execute("UPDATE ballot_checks SET status='covered' WHERE id=?", (row["id"],))
            # 后到的历史详情纠正临时归属，只撤销仍由这条公告推断的票。
            if row["status"] == "inferred":
                conn.execute("DELETE FROM votes WHERE game_id=? AND hint_id=?", (gid, row["id"]))


def save_ballots(conn, gid, ballots, context):
    for ballot in ballots:
        day, number, kind = ballot.day, ballot.round, ballot.kind
        if (ballot.source not in ("announcement", "overview") or kind not in KINDS
                or not ballot.votes or not all(_vote_pair(*pair) for pair in ballot.votes)
                or len(dict(ballot.votes)) != len(set(ballot.votes))
                or (day is not None and not _positive(day))
                or (number is not None and not _positive(number))
                or (kind == "sheriff_vote" and day not in (None, 1))):
            continue
        if kind == "sheriff_vote":
            day = 1
        if number is None:
            _queue(conn, gid, ballot, "投票轮次不明")
        elif day is not None:
            _merge(conn, gid, ballot, day)
        else:
            current = context.get("current_day")
            check = _queue(conn, gid, ballot, "投票天数不明", context.get("day"))
            if (check["status"] == "pending" and ballot.source == "announcement"
                    and _positive(current) and context.get("day") == current
                    and check["seen_day"] in (None, current) and context.get("current_banner") == kind):
                groups = _groups(conn, gid, kind, number)
                # 历史页可能只读到一部分。跨日有相同票对先待核对，不能拼入今天。
                incoming = set(ballot.votes)
                if any(incoming <= pairs or (old_day != current and incoming & pairs)
                       for old_day, pairs in groups.items()):
                    continue
                _merge(conn, gid, ballot, current, check["id"])
                conn.execute("UPDATE ballot_checks SET status='inferred' WHERE id=?", (check["id"],))
    _reconcile(conn, gid)


def set_vote(conn, gid, payload):
    day, kind, number = (payload.get(field) for field in ("day", "kind", "round"))
    voter, target = payload.get("voter"), payload.get("target")
    if not _valid_key(day, kind, number):
        raise ValueError("请指定有效天数、投票类型和投票轮次，警长票限第 1 天")
    if "target" not in payload or not _vote_pair(voter, 0 if target is None else target):
        raise ValueError("投票人和目标须为 1–12 号，弃票目标为 0，清除用 null")
    if "tied" in payload and type(payload["tied"]) is not bool:
        raise ValueError("平票标记须为布尔值")
    key = (gid, day, kind, number)
    _write(conn, key, voter, target, "manual")
    if "tied" in payload:
        _tie(conn, key, payload["tied"], manual=True)
    _reconcile(conn, gid)


def resolve_ballot(conn, gid, payload):
    pid, decision = payload.get("pending_id"), payload.get("decision")
    if not _positive(pid) or decision not in ("accept", "dismiss"):
        raise ValueError("请指定待核对记录和处理方式")
    row = conn.execute("""
        SELECT * FROM ballot_checks WHERE id=? AND game_id=? AND status='pending'""",
                       (pid, gid)).fetchone()
    if not row:
        raise LookupError("无此待核对记录")
    if decision == "accept":
        day, number = payload.get("day"), payload.get("round")
        if not _valid_key(day, row["kind"], number):
            raise ValueError("请指定有效天数和投票轮次，警长票限第 1 天")
        key = (gid, day, row["kind"], number)
        pairs = json.loads(row["pairs"])
        for voter, target in pairs:
            old = _existing(conn, key, voter)
            if old and old["source"] == "manual" and old["target"] != target:
                raise ValueError(f"{voter} 号已有手工更正，请单独核对")
        for voter, target in pairs:
            _write(conn, key, voter, target, "manual")
        _tie(conn, key, row["tied"])
    conn.execute("UPDATE ballot_checks SET status=? WHERE id=?", (decision, pid))
    _reconcile(conn, gid)


def _speeches(players, segments, events):
    # 观察没有音频。与同一人同一轮的采音重叠时，以可编辑的段为准。
    recorded = defaultdict(list)
    for segment in segments:
        # 旧库可能有未绑定座位的记录。保留原段，不能归入 0 号或最后一座。
        if type(segment["seat"]) is not int or not 1 <= segment["seat"] <= 12:
            continue
        if segment["channel"] == "mic" and not (segment["text"] or segment["note"]):
            continue
        players[segment["seat"] - 1]["speeches"].append(segment)
        recorded[segment["seat"], segment["day"], segment["round"]].append(segment)
    for event in events:
        if type(event["seat"]) is not int or not 1 <= event["seat"] <= 12:
            continue
        start = event["start_ms"]
        end = start + event["duration_ms"]
        same_turn = recorded[event["seat"], event["day"], event["round"]]
        if any((not row["phase"] or row["phase"] == event["phase"])
               and (row["end_ms"] is None or max(row["end_ms"], row["start_ms"] + 1) > start)
               and row["start_ms"] < max(end, start + 1) for row in same_turn):
            continue
        players[event["seat"] - 1]["speeches"].append(
            dict(event, channel="observation", text="", note="", seq=None))
    for player in players:
        player["speeches"].sort(key=lambda item: (item["start_ms"], item["id"]))


def summary(conn, gid, segments, events):
    if gid is None:
        return {"votes": [], "pending_ballots": [], "players": []}
    players = [dict(seat=seat, speeches=[], cast=[], received=[]) for seat in range(1, 13)]
    _speeches(players, segments, events)
    votes = []
    for row in conn.execute("""
            SELECT v.day,v.kind,v."round",v.voter,v.target,v.source,COALESCE(r.tied,0) AS tied
            FROM votes v LEFT JOIN vote_rounds r USING(game_id,day,kind,"round")
            WHERE v.game_id=? AND v.target IS NOT NULL
            ORDER BY v.day,v.kind DESC,v."round",v.voter""", (gid,)):
        vote = dict(row, tied=bool(row["tied"]))
        votes.append(vote)
        players[vote["voter"] - 1]["cast"].append(vote)
        if vote["target"]:
            players[vote["target"] - 1]["received"].append(vote)
    pending = []
    for row in conn.execute("""
            SELECT * FROM ballot_checks WHERE game_id=? AND status='pending' ORDER BY id""", (gid,)):
        pending.append(dict(id=row["id"], day=row["day"] or None, round=row["round"] or None,
                            kind=row["kind"], votes=json.loads(row["pairs"]), source=row["source"],
                            tied=bool(row["tied"]), reason=row["reason"]))
    return {"votes": votes, "pending_ballots": pending, "players": players}


def _label(vote):
    day = f"第{vote['day']}天" if vote["day"] else "天数待定"
    number = f"第{vote['round']}轮" if vote["round"] else "轮次待定"
    if (vote["round"] or 0) > 1:
        number += "（重投）"
    return f"{day} {KINDS[vote['kind']]} {number}" + (" 平票" if vote["tied"] else "")


def _target(target):
    return f"{target}号" if target else "弃票"


def _system_zone():
    # Django 可能已经改写进程 TZ。按本机系统时区计算发言当日的夏令时。
    try:
        with open("/etc/localtime", "rb") as file:
            return ZoneInfo.from_file(file)
    except (OSError, ValueError):
        return timezone.utc


def _time(instant):
    return instant.strftime("%H:%M:%S.%f")[:-3]


def markdown(data, my_seat):
    zone = _system_zone()
    lines = []
    for player in data["players"]:
        if not (player["speeches"] or player["cast"] or player["received"]):
            continue
        if not lines:
            lines.append("## 玩家档案")
        seat = player["seat"]
        lines.extend(["", f"### {seat}号" + ("（我）" if seat == my_seat else "")])
        for item in player["speeches"]:
            phase = _PHASES.get(item["phase"], "阶段未记")
            start = datetime.fromtimestamp(item["start_ms"] / 1000, zone)
            end = (_time(datetime.fromtimestamp(item["end_ms"] / 1000, zone))
                   if item["end_ms"] is not None else "进行中")
            duration = f" {item['duration_ms']}毫秒" if item["duration_ms"] is not None else ""
            detail = ("仅观察" if item["channel"] == "observation"
                      else f"[转写与手记 #{item['id']}](#segment-{item['id']})")
            lines.append(f"- 第{item['day']}天 第{item['round']}轮 {phase} "
                         f"{_time(start)}–{end} UTC{start:%z}{duration} {detail}")
        for vote in player["cast"]:
            action = f"投给{_target(vote['target'])}" if vote["target"] else "弃票"
            lines.append(f"- {_label(vote)} {action}")
        for vote in player["received"]:
            lines.append(f"- {_label(vote)} 收到{vote['voter']}号的票")
    if data["pending_ballots"]:
        lines.extend(["", "## 待核对"])
        for row in data["pending_ballots"]:
            pairs = "、".join(f"{v}号→{_target(t)}" for v, t in row["votes"])
            lines.append(f"- {_label(row)} {pairs}（{row['reason']}）")
    return "\n".join(lines)
