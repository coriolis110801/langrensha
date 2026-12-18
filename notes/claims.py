"""只核对玩家手动说法。调用方持有数据库锁，写入与幂等记录共用事务。"""

import json
from collections import defaultdict
from datetime import datetime, timezone
from html import escape

from notes import boards, db


def _enabled(board):
    return board["source"] in ("manual", "auto") and board["name"] in ("镜隐迷踪", "奇迹商人")


def _integer(value, label, limit):
    if type(value) is not int or not 1 <= value <= limit:
        raise db.ApiError(f"{label}须为 1–{limit} 的整数")
    return value


def _validate(item, board):
    if not isinstance(item, dict) or not isinstance(item.get("note", ""), str):
        raise db.ApiError("说法或备注无效")
    speaker = _integer(item.get("speaker"), "报告者座号", 12)
    kind = item.get("kind")
    allowed = {"speaker", "kind", "note"}
    if kind == "role" or (kind == "mirror" and board["name"] == "镜隐迷踪"):
        allowed.add("role")
        role = item.get("role")
        if not isinstance(role, str) or (role not in board["roles"] and
                                        not (role == "猎人" and board["name"] == "奇迹商人")):
            raise db.ApiError("请填写本板具体身份")
        if kind == "mirror":
            allowed.update(("night", "target"))
            _integer(item.get("night"), "查验夜", 2**31 - 1)
            _integer(item.get("target"), "查验目标", 12)
    elif kind == "gift" and board["name"] == "奇迹商人":
        allowed.update(("merchant", "lucky", "night", "skill", "usage"))
        merchant = _integer(item.get("merchant"), "商人座号", 12)
        lucky = _integer(item.get("lucky"), "幸运儿座号", 12)
        if merchant == lucky or speaker not in (merchant, lucky):
            raise db.ApiError("商人与幸运儿须不同座，报告者须为双方之一")
        night = _integer(item.get("night"), "赠送夜", 2**31 - 1)
        if item.get("skill") not in ("查验", "毒药", "守护"):
            raise db.ApiError("赠送技能无效")
        if item.get("usage") not in ("已用", "未用", "未透露"):
            raise db.ApiError("使用情况无效")
        if item["usage"] == "已用":
            allowed.update(("use_night", "target"))
            if _integer(item.get("use_night", night), "使用夜", 2**31 - 1) < night:
                raise db.ApiError("使用夜不能早于赠送夜")
            if "target" in item:
                _integer(item["target"], "使用目标", 12)
            if item["skill"] == "查验":
                allowed.add("result")
                if "result" in item and item["result"] not in ("好人", "狼人"):
                    raise db.ApiError("查验结果须为好人或狼人")
    else:
        raise db.ApiError("本板不支持这种说法")
    if item.keys() - allowed:
        raise db.ApiError("包含与当前说法无关的字段")


def write(conn, gid, payload):
    if not db.get_game(conn, gid):
        raise db.ApiError("无此局", 404)
    board = boards.get(conn, gid)
    name = board["name"]
    op = payload["op"]
    withdraw = op == "withdraw_claim"
    fields = {"request_id", "op", "game_id", "board"}
    if not withdraw:
        fields.add("claim")
    if op != "add_claim":
        fields.update(("id", "rev"))
    if fields != payload.keys() or not isinstance(payload["board"], str):
        raise db.ApiError("请核对说法请求字段")
    if not _enabled(board) or payload["board"] != name:
        raise db.ApiError("板名已变更或暂不支持，请刷新", 409)
    now = db.now_ms()
    if op == "add_claim":
        # BEGIN IMMEDIATE 内分配全库唯一编号，旧局的 id 不能指向另一局。
        cid = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM claim_versions").fetchone()[0]
        rev, created = 1, now
    else:
        cid = _integer(payload["id"], "说法编号", 2**63 - 1)
        expected = _integer(payload["rev"], "说法版本", 2**63 - 1)
        last = conn.execute("""
            SELECT * FROM claim_versions WHERE game_id=? AND board=? AND id=?
            ORDER BY rev DESC LIMIT 1""", (gid, name, cid)).fetchone()
        if not last:
            raise db.ApiError("本局本板无此说法", 404)
        if last["withdrawn"] or expected != last["rev"]:
            raise db.ApiError("说法已撤回或已修改，请刷新", 409)
        rev, created = expected + 1, last["created_ms"]
    if withdraw:
        content = last["claim"]
    else:
        _validate(payload["claim"], board)
        content = json.dumps(payload["claim"], ensure_ascii=False)
    conn.execute("""
        INSERT INTO claim_versions(game_id,board,id,rev,created_ms,changed_ms,withdrawn,claim)
        VALUES (?,?,?,?,?,?,?,?)""", (gid, name, cid, rev, created, now, withdraw, content))


def summary(conn, gid, board, players):
    versions = defaultdict(list)
    if _enabled(board):
        for row in conn.execute("""
                SELECT * FROM claim_versions WHERE game_id=? AND board=?
                ORDER BY created_ms,id,rev""", (gid, board["name"])):
            versions[row["id"]].append(dict(row, claim=json.loads(row["claim"]),
                                            withdrawn=bool(row["withdrawn"])))
    records = [dict(rows[-1], history=rows[:-1]) for rows in versions.values()]
    active = [row for row in records if not row["withdrawn"]]
    if active:
        for player in players:
            player["claim_ids"] = []
        for row in active:
            item = row["claim"]
            for seat in {item[k] for k in ("speaker", "target", "lucky", "merchant") if k in item}:
                players[seat - 1]["claim_ids"].append(row["id"])
    return {"claims": records, "warnings": _warnings(active, board)}


def _warnings(active, board):
    warnings = []
    roles = defaultdict(dict)
    gifts = defaultdict(list)
    for row in active:
        item, cid = row["claim"], row["id"]
        if item["kind"] == "gift":
            gifts[tuple(item[k] for k in ("merchant", "lucky", "night", "skill"))].append(row)
            roles["奇迹商人"][cid] = item["merchant"]
        else:
            # 转述查验只涉及被验者的具体身份，不代报告者自称魔镜少女。
            role = item["role"]
            if board["roles"].get(role) == 1:
                roles[role][cid] = item.get("target", item["speaker"])
            elif role == "猎人" and board["name"] == "奇迹商人":
                warnings.append(dict(message="本板无猎人，请核对自称身份。", claim_ids=[cid]))

    for role, reports in roles.items():
        seats = sorted(set(reports.values()))
        if len(seats) > 1:
            names = "、".join(f"{seat}号" for seat in seats)
            message = f"{role}只有一名，请核对涉及{names}的说法。"
            if board["name"] == "镜隐迷踪":
                message += "查验还需考虑觉醒隐狼模仿的可能。"
            warnings.append(dict(message=message, claim_ids=list(reports)))
    if len(gifts) > 1:
        warnings.append(dict(message="整局只能赠送一次，请核对商人、幸运儿、赠送夜和技能。",
                             claim_ids=[r["id"] for r in active if r["claim"]["kind"] == "gift"]))
    for rows in gifts.values():
        for key, label in (("usage", "使用情况"), ("use_night", "使用夜"),
                           ("target", "目标"), ("result", "查验结果")):
            known = {r["id"]: r["claim"][key] for r in rows
                     if key in r["claim"] and r["claim"][key] != "未透露"}
            if len(set(known.values())) > 1:
                warnings.append(dict(message=f"赠送技能的{label}说法不一致，请核对。", claim_ids=list(known)))
    return warnings


def _description(row):
    item = row["claim"]
    speaker = f"{item['speaker']}号"
    if item["kind"] == "role":
        text = f"{speaker}自称{item['role']}"
    elif item["kind"] == "mirror":
        text = f"{speaker}报魔镜少女第{item['night']}夜查验{item['target']}号为{item['role']}"
    else:
        text = (f"{speaker}报第{item['night']}夜商人{item['merchant']}号 → 幸运儿{item['lucky']}号"
                f"（{item['skill']}，{item['usage']}）")
        if "use_night" in item:
            text += f"第{item['use_night']}夜使用"
        if "target" in item:
            text += f" → {item['target']}号"
        if "result" in item:
            text += f" 报查验结果为{item['result']}"
    if item.get("note"):
        text += " 备注 " + escape(item["note"]).replace("\n", "\n  ")
    stamp = datetime.fromtimestamp(row["changed_ms"] / 1000, timezone.utc)
    return f"#{row['id']} 第{row['rev']}版 {stamp.isoformat(timespec='milliseconds')} {text}"


def markdown(data):
    if not data["claims"]:
        return []
    lines = ["", "## 玩家说法（待验证）", ""]
    lines.extend(f"- {tip}" for tip in data["board"]["tips"])
    history = []
    for row in data["claims"]:
        if not row["withdrawn"]:
            lines.append("- " + _description(row))
        history.extend(row["history"])
        if row["withdrawn"]:
            history.append(row)
    for warning in data["warnings"]:
        refs = "、".join(f"#{cid}" for cid in warning["claim_ids"])
        lines.append(f"- {refs} {warning['message']}")
    if history:
        lines.extend(["", "### 修订与撤回历史", ""])
        for row in sorted(history, key=lambda r: (r["changed_ms"], r["id"], r["rev"])):
            lines.append(("- 已撤回 " if row["withdrawn"] else "- 旧版 ") + _description(row))
    return lines
