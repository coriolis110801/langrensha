"""写操作以 request_id + op 幂等，哈希与结果同一事务。"""

import hashlib
import json
import threading

from notes import archive, boards, capture, claims, db, review, timeline, vision

_action_lock = threading.Lock()


class Outcome:
    def __init__(self, gid=None, error=None, status=None):
        self.gid = gid
        self.error = error
        if status is None:
            status = 400 if error else 200
        self.status = status


def handle(payload):
    if not isinstance(payload, dict):
        return 400, _fail("请求体须为 JSON 对象")
    try:
        request_id = _request_id(payload)
        op = _op_name(payload)
    except db.ApiError as exc:
        return exc.status, _fail(exc.message)
    digest = _digest(payload)
    # 复核停用不等待采集启动或换座清流，凭证与队列只由 db.lock 保护。
    if op == "review_off":
        try:
            return _op_review_off(payload, request_id, op, digest)
        except db.ApiError as exc:
            return exc.status, _fail(exc.message)
    with _action_lock:
        try:
            hit = _peek(request_id, op, digest)
            if hit is not None:
                return hit
            result = _OPS[op](payload, request_id, op, digest)
            if result[0] == 200:
                speaker.after_action(op, payload.get("game_id"))
            return result
        except db.ApiError as exc:
            if not exc.store:
                return exc.status, _fail(exc.message)
            return _save(
                request_id,
                op,
                digest,
                lambda _conn: Outcome(error=exc.message, status=exc.status),
            )


def state(game_id, review_token=None):
    capture.touch()
    with db.lock:
        conn = db.connect()
        if game_id is None:
            game = db.latest_game(conn)
        else:
            game = db.get_game(conn, game_id)
            if game is None:
                raise db.ApiError("无此局", 404)
        segments = db.list_segments(conn, game["id"]) if game else []
        games = db.all_games(conn)
        events = timeline.events(conn, game["id"], db.now_ms()) if game else []
        body = {
            "ok": True,
            "demo": bool(game and game["mode"] == "demo"),
            "error": game["error"] if game else "",
            "game": _game_json(game),
            "interim": _interim_json(game),
            "segments": [_segment_json(row) for row in segments],
            "games": [_game_brief(row) for row in games],
            "timeline": events,
            **_summary(conn, game["id"] if game else None, segments, events),
        }
        session = capture.current()
        if game:
            review_state = review.status(game["id"], review_token)
            if review_state:
                body["game"]["review"] = review_state
        if game and session and session.game_id == game["id"] and session.mode == "live":
            body["game"]["asr"] = session.asr
        if segments:
            originals = db.originals(conn, game["id"])
            for item in body["segments"]:
                if item["id"] in originals:
                    item["originals"] = originals[item["id"]]
    return _dumps(body)


def _summary(conn, gid, segments, events):
    data = archive.summary(conn, gid, segments, events)
    data["board"] = boards.get(conn, gid)
    data.update(claims.summary(conn, gid, data["board"], data["players"]))
    return data


def export_text(game_id):
    with db.lock:
        conn = db.connect()
        game = db.get_game(conn, game_id)
        if game is None:
            raise db.ApiError("无此局", 404)
        segments = db.list_segments(conn, game_id)
        events = timeline.events(conn, game_id, db.now_ms())
        return _markdown(game, segments, _summary(conn, game_id, segments, events))


def _op_new_game(payload, request_id, op, digest):
    my_seat = _seat(payload.get("my_seat"))

    def mutate(conn):
        if db.any_live(conn):
            return Outcome(error="已有进行中的局")
        previous = db.latest_game(conn)
        if previous:
            timeline.close(conn, previous["id"], db.now_ms())
        gid = db.insert_game(conn, my_seat, db.now_ms())
        if payload.get("review_audio") is True:
            db.mark_single_channel(conn, gid)
        return Outcome(gid=gid)

    status, body = _save(request_id, op, digest, mutate)
    if status == 200:
        with db.lock:
            review.stop()
            if payload.get("review_audio") is True:
                data = json.loads(body)
                # 仅首次建局响应返回凭证，不将其写入幂等记录。
                data["review_token"] = review.issue(data["game_id"])
                body = _dumps(data)
    return status, body


def _op_review_off(payload, request_id, op, digest):
    gid = _game_id(payload)

    def mutate(conn):
        review.stop(gid)
        return Outcome(gid=gid)

    return _save(request_id, op, digest, mutate)


def _op_select(payload, request_id, op, digest):
    game_id = _game_id(payload)
    if "seat" not in payload:
        raise db.ApiError("缺少座位")
    seat = _seat(payload.get("seat"), allow_null=True)
    return _select(game_id, seat, action=(request_id, op, digest))


def _op_context(payload, request_id, op, digest):
    gid = _game_id(payload)
    day, number, phase = (payload.get(key) for key in ("day", "round", "phase"))
    if any(type(value) is not int or not 1 <= value <= 2**31 - 1 for value in (day, number)):
        raise db.ApiError("天数和轮次须为正整数")
    if "phase" not in payload or (phase is not None and (
            not isinstance(phase, str) or phase not in timeline.PHASES)):
        raise db.ApiError("阶段无效")
    with db.lock:
        game = db.get_game(db.connect(), gid)
        if not game:
            raise db.ApiError("无此局", 404)
    ctx = timeline.Context(day, number, phase, True, phase if phase in timeline.VOTE else None)
    return _select(gid, game["selected_seat"], action=(request_id, op, digest), context=ctx)


def _select(game_id, seat, *, action=None, guard=None, context=None, record=None):
    """调用方持有动作锁。自动识别带快照校验，可在同一事务记录观测。"""
    def read(conn):
        return guard(conn) if guard else db.get_game(conn, game_id)

    with db.lock:
        game = read(db.connect())
        if game is None:
            raise db.ApiError("无此局", 404)
        if game["status"] == "stopped":
            raise db.ApiError("当前状态不能执行")
        if action and action[1] == "select" and game["status"] == "live" and seat is None:
            raise db.ApiError("采集中请先暂停再清空发言人")
        old = timeline.Context.current(game)
        ctx = context or old
        changed = ((seat, ctx.day, ctx.round, ctx.phase) !=
                   (game["selected_seat"], old.day, old.round, old.phase))
        if guard and not changed and ctx == old and not record:
            return game
        session = capture.current() if changed and game["status"] == "live" else None
        if session and session.game_id != game_id:
            session = None

    if session is not None:
        session.hold = True
    try:
        if session is not None and not capture.wait_flush(session, capture.FLUSH_TIMEOUT):
            raise db.ApiError("刷新超时")

        def mutate(conn):
            current = read(conn)
            if current is None:
                return Outcome(error="无此局", status=404)
            if current["status"] == "stopped":
                return Outcome(error="当前状态不能执行")
            now = db.now_ms()
            cut = changed and current["status"] == "live"
            if cut:
                db.close_open(conn, game_id, now, interrupted=False)
            if changed or ctx != old:
                conn.execute("""
                    UPDATE games SET selected_seat=?, day=?, "round"=?, phase=?, day_known=?,
                                     round_source=? WHERE id=?""",
                             (seat, ctx.day, ctx.round, ctx.phase, ctx.known, ctx.source, game_id))
                current = db.get_game(conn, game_id)
            if action:
                timeline.close(conn, game_id, now)
            elif record:
                record(conn, now)
            if cut:
                db.open_turn(conn, current, now)
            return Outcome(gid=game_id)

        if action:
            return _save(*action, mutate)
        with db.lock:
            conn = db.connect()
            with db.transaction(conn):
                mutate(conn)
                return db.get_game(conn, game_id)
    finally:
        if session is not None:
            session.hold = False


speaker = vision.Vision(_action_lock, _select)


def _op_start(payload, request_id, op, digest):
    _consent(payload)
    game_id = _game_id(payload)
    _require_startable(game_id, kind="start")
    token = payload.get("review_token") if payload.get("review_audio") is True else None
    return _launch(game_id, "start", request_id, op, digest, default_seat=False, review_token=token)


def _op_start_demo(payload, request_id, op, digest):
    _consent(payload)
    game_id = _game_id(payload)
    _require_startable(game_id, kind="demo")
    return _launch(game_id, "demo", request_id, op, digest, default_seat=True)


def _op_resume(payload, request_id, op, digest):
    _consent(payload)
    game_id = _game_id(payload)
    _require_startable(game_id, kind="resume")
    return _launch(game_id, "resume", request_id, op, digest, default_seat=False)


def _op_pause(payload, request_id, op, digest):
    game_id = _require_status(payload, {"live"})
    capture.release_game(game_id, capture.FLUSH_TIMEOUT)
    return _finish(request_id, op, digest, game_id, status="paused")


def _op_stop(payload, request_id, op, digest):
    game_id = _game_id(payload)
    with db.lock:
        game = db.get_game(db.connect(), game_id)
        if game is None:
            raise db.ApiError("无此局", 404)
        if game["status"] == "stopped":
            raise db.ApiError("当前状态不能执行")
        running = game["status"] == "live"
    if running:
        capture.release_game(game_id, capture.STOP_TIMEOUT)
    return _finish(request_id, op, digest, game_id, status="stopped")


def _op_next_day(payload, request_id, op, digest):
    return _advance(payload, request_id, op, digest, next_day=True)


def _op_next_round(payload, request_id, op, digest):
    return _advance(payload, request_id, op, digest, next_day=False)


def _op_edit(payload, request_id, op, digest):
    game_id = _game_id(payload)
    segment_id = payload.get("segment_id")
    if type(segment_id) is not int:
        raise db.ApiError("segment_id 无效")
    fields = {}
    if "seat" in payload:
        fields["seat"] = _seat(payload.get("seat"))
    if "text" in payload:
        if type(payload.get("text")) is not str:
            raise db.ApiError("文字无效")
        fields["text"] = payload["text"]
    if "note" in payload:
        if type(payload.get("note")) is not str:
            raise db.ApiError("手记无效")
        fields["note"] = payload["note"]
    if not fields:
        raise db.ApiError("没有要修改的字段")

    def mutate(conn):
        game = db.get_game(conn, game_id)
        if game is None:
            return Outcome(error="无此局", status=404)
        segment = db.get_segment(conn, segment_id)
        if segment is None or segment["game_id"] != game_id:
            return Outcome(error="无此发言", status=404)
        if segment["end_ms"] is None:
            return Outcome(error="只能修改已结束发言")
        if "seat" in fields and segment["channel"] == "mic" and fields["seat"] != game["my_seat"]:
            return Outcome(error="麦克风座位固定为我的座位")
        assignments = []
        values = []
        for key in ("seat", "text", "note"):
            if key in fields:
                assignments.append(f"{key}=?")
                values.append(fields[key])
        values.append(segment_id)
        conn.execute(
            f"UPDATE segments SET {', '.join(assignments)} WHERE id=?",
            values,
        )
        review.edited(game_id, segment_id)
        return Outcome(gid=game_id)

    return _save(request_id, op, digest, mutate)


def _op_board(payload, request_id, op, digest):
    gid = _game_id(payload)
    if not 1 <= gid <= 2**63 - 1:
        raise db.ApiError("game_id 无效")
    if "name" not in payload:
        raise db.ApiError("缺少板名")

    def mutate(conn):
        if not db.get_game(conn, gid):
            return Outcome(error="无此局", status=404)
        try:
            boards.set_manual(conn, gid, payload["name"])
        except ValueError as exc:
            return Outcome(error=str(exc))
        return Outcome(gid=gid)

    return _save(request_id, op, digest, mutate)


def _op_vote(payload, request_id, op, digest):
    game_id = _game_id(payload)
    if not 1 <= game_id <= 2**63 - 1:
        raise db.ApiError("game_id 无效")

    def mutate(conn):
        if not db.get_game(conn, game_id):
            raise db.ApiError("无此局", 404)
        try:
            if op == "set_vote":
                archive.set_vote(conn, game_id, payload)
            else:
                archive.resolve_ballot(conn, game_id, payload)
        except LookupError as exc:
            raise db.ApiError(str(exc), 404) from None
        except ValueError as exc:
            raise db.ApiError(str(exc)) from None
        return Outcome(gid=game_id)

    return _save(request_id, op, digest, mutate)


def _op_claim(payload, request_id, op, digest):
    gid = _game_id(payload)
    if not 1 <= gid <= 2**63 - 1:
        raise db.ApiError("game_id 无效")

    def mutate(conn):
        claims.write(conn, gid, payload)
        return Outcome(gid=gid)

    return _save(request_id, op, digest, mutate)


_OPS = {
    "review_off": _op_review_off,
    "add_claim": _op_claim,
    "edit_claim": _op_claim,
    "withdraw_claim": _op_claim,
    "set_board": _op_board,
    "set_vote": _op_vote,
    "resolve_ballot": _op_vote,
    "new_game": _op_new_game,
    "select": _op_select,
    "set_context": _op_context,
    "start": _op_start,
    "start_demo": _op_start_demo,
    "resume": _op_resume,
    "pause": _op_pause,
    "stop": _op_stop,
    "next_day": _op_next_day,
    "next_round": _op_next_round,
    "edit": _op_edit,
}


def _launch(game_id, kind, request_id, op, digest, *, default_seat, review_token=None):
    try:
        session = capture.begin(game_id, "demo" if kind == "demo" else "live")
    except db.ApiError as exc:
        return _save(
            request_id,
            op,
            digest,
            lambda conn: _record_start_error(conn, game_id, exc.message),
        )
    try:
        def mutate(conn):
            return _arm_game(conn, game_id, kind, default_seat)

        status, body = _save(request_id, op, digest, mutate)
    except Exception:
        capture.abort(session)
        raise
    if status == 200:
        capture.bind(session)
        with db.lock:
            review.activate(session, review_token)
        capture.arm(session)
    else:
        capture.abort(session)
    return status, body


def _arm_game(conn, game_id, kind, default_seat):
    game = db.get_game(conn, game_id)
    if game is None:
        return Outcome(error="无此局", status=404)
    if not _can_run(game, kind):
        return Outcome(error="当前状态不能执行")
    if db.other_live(conn, game_id):
        return Outcome(error="已有进行中的局")
    seat = game["selected_seat"]
    if seat is None:
        if not default_seat:
            return Outcome(error="须先选择座位")
        seat = 1 if game["my_seat"] != 1 else 2
    mode = "demo" if kind == "demo" else "live"
    conn.execute(
        """
        UPDATE games
        SET status='live', mode=?, consent=1, selected_seat=?, error=''
        WHERE id=?
        """,
        (mode, seat, game_id),
    )
    db.open_turn(conn, db.get_game(conn, game_id), db.now_ms())
    return Outcome(gid=game_id)


def _record_start_error(conn, game_id, message):
    game = db.get_game(conn, game_id)
    if game is None:
        return Outcome(error="无此局", status=404)
    db.set_error(conn, game_id, message)
    return Outcome(error=message)


def _finish(request_id, op, digest, game_id, *, status, day=None, round_no=None, clear_seat=False):
    def mutate(conn):
        game = db.get_game(conn, game_id)
        if game is None:
            return Outcome(error="无此局", status=404)
        if status == "paused" and game["status"] == "paused" and day is None and round_no is None:
            return Outcome(gid=game_id)
        if status == "stopped" and game["status"] == "stopped":
            return Outcome(error="当前状态不能执行")
        if game["status"] == "stopped":
            return Outcome(error="当前状态不能执行")
        now = db.now_ms()
        db.close_open(conn, game_id, now, interrupted=False)
        timeline.close(conn, game_id, now)
        fields = ["status=?"]
        values = [status]
        if clear_seat:
            fields.extend(("selected_seat=NULL", "phase=NULL", "round_source=NULL", "day_known=1"))
        if day is not None:
            fields.append("day=?")
            values.append(day)
        if round_no is not None:
            fields.append('"round"=?')
            values.append(round_no)
        values.append(game_id)
        conn.execute(f"UPDATE games SET {', '.join(fields)} WHERE id=?", values)
        db.interims.pop(game_id, None)
        return Outcome(gid=game_id)

    result = _save(request_id, op, digest, mutate)
    if result[0] == 200:
        with db.lock:
            capture.clear_if(game_id)
    return result


def _advance(payload, request_id, op, digest, *, next_day):
    game_id = _game_id(payload)
    with db.lock:
        game = db.get_game(db.connect(), game_id)
        if game is None:
            raise db.ApiError("无此局", 404)
        if game["status"] == "stopped":
            raise db.ApiError("当前状态不能执行")
        running = game["status"] == "live"
        day = game["day"] + 1 if next_day else game["day"]
        round_no = 1 if next_day else game["round"] + 1
        status = "idle" if game["status"] == "idle" else "paused"
    if running:
        capture.release_game(game_id, capture.FLUSH_TIMEOUT)
    return _finish(
        request_id,
        op,
        digest,
        game_id,
        status=status,
        day=day,
        round_no=round_no,
        clear_seat=True,
    )


def _require_startable(game_id, *, kind):
    with db.lock:
        game = db.get_game(db.connect(), game_id)
        if game is None:
            raise db.ApiError("无此局", 404)
        if not _can_run(game, kind):
            raise db.ApiError("当前状态不能执行")
        if db.other_live(db.connect(), game_id):
            raise db.ApiError("已有进行中的局")
        if kind != "demo" and game["selected_seat"] is None:
            raise db.ApiError("须先选择座位")


def _can_run(game, kind):
    if kind == "demo":
        if game["status"] == "idle" and game["mode"] in (None, "demo"):
            return True
        return game["status"] == "paused" and game["mode"] == "demo"
    if kind == "start":
        return game["status"] == "idle" and game["mode"] in (None, "live")
    if kind == "resume":
        return game["status"] == "paused" and game["mode"] == "live"
    return False


def _require_status(payload, allowed):
    game_id = _game_id(payload)
    with db.lock:
        game = db.get_game(db.connect(), game_id)
        if game is None:
            raise db.ApiError("无此局", 404)
        if game["status"] not in allowed:
            raise db.ApiError("当前状态不能执行")
    return game_id


def _peek(request_id, op, digest):
    with db.lock:
        row = db.find_action(db.connect(), request_id, op)
    if row is None:
        return None
    if row["payload_hash"] != digest:
        raise db.ApiError("幂等冲突", 409, store=False)
    return row["status_code"], row["response"]


def _save(request_id, op, digest, mutate):
    with db.lock:
        conn = db.connect()
        with db.transaction(conn):
            row = db.find_action(conn, request_id, op)
            if row is not None:
                if row["payload_hash"] != digest:
                    raise db.ApiError("幂等冲突", 409, store=False)
                return row["status_code"], row["response"]
            outcome = mutate(conn)
            if outcome.error:
                status, body = outcome.status, _fail(outcome.error)
            else:
                status, body = 200, _ok(request_id, outcome.gid)
            db.insert_action(conn, request_id, op, digest, status, body)
            return status, body


def _request_id(payload):
    request_id = payload.get("request_id")
    if type(request_id) is not str or not 1 <= len(request_id) <= 64:
        raise db.ApiError("request_id 长度须为 1–64")
    return request_id


def _op_name(payload):
    op = payload.get("op")
    if type(op) is not str or op not in _OPS:
        raise db.ApiError("未知操作")
    return op


def _game_id(payload):
    if "game_id" not in payload:
        raise db.ApiError("缺少 game_id")
    game_id = payload["game_id"]
    if type(game_id) is not int:
        raise db.ApiError("game_id 无效")
    return game_id


def _seat(value, allow_null=False):
    if allow_null and value is None:
        return None
    if type(value) is not int or not 1 <= value <= 12:
        raise db.ApiError("座位须为 1–12 的整数")
    return value


def _consent(payload):
    if payload.get("consent") is not True:
        raise db.ApiError("须确认同意")


def _digest(payload):
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _dumps(body):
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


def _ok(request_id, game_id):
    return _dumps({"ok": True, "request_id": request_id, "game_id": game_id})


def _fail(message):
    return _dumps({"ok": False, "error": message})


def _game_json(game):
    if game is None:
        return None
    return {
        "id": game["id"],
        "my_seat": game["my_seat"],
        "day": game["day"],
        "round": game["round"],
        "phase": game["phase"],
        "status": game["status"],
        "selected_seat": game["selected_seat"],
        "consent": game["consent"],
        "mode": game["mode"],
        "created_ms": game["created_ms"],
    }


def _game_brief(row):
    return {
        "id": row["id"],
        "my_seat": row["my_seat"],
        "day": row["day"],
        "round": row["round"],
        "status": row["status"],
        "demo": row["mode"] == "demo",
        "created_ms": row["created_ms"],
    }


def _segment_json(row):
    return {
        "id": row["id"],
        "day": row["day"],
        "round": row["round"],
        "seq": row["seq"],
        "phase": row["phase"],
        "channel": row["channel"],
        "seat": row["seat"],
        "start_ms": row["start_ms"],
        "end_ms": row["end_ms"],
        "duration_ms": row["duration_ms"],
        "text": row["text"],
        "note": row["note"],
    }


def _interim_json(game):
    empty = {"mic": "", "game": ""}
    if game is None or game["status"] != "live":
        return empty
    data = db.interims.get(game["id"]) or empty
    return {"mic": data.get("mic", ""), "game": data.get("game", "")}


def _markdown(game, segments, data):
    board = data["board"]
    lines = ["演示" if game["mode"] == "demo" else f"第{game['id']}局", ""]
    label = board["name"] or ("暂不支持" if board["source"] == "unsupported" else "未确认")
    lines.extend([f"板名：{label}", ""])
    for segment in segments:
        lines.append(f'<a id="segment-{segment["id"]}"></a>')
        if segment["duration_ms"] is None:
            duration = "未结束"
        else:
            duration = f"{segment['duration_ms']}毫秒"
        channel = "游戏" if segment["channel"] == "game" else "麦"
        lines.append(
            f"第{segment['day']}天 第{segment['round']}轮 顺序{segment['seq']} "
            f"座位{segment['seat']} {channel} {duration}"
        )
        lines.append(segment["text"])
        lines.append(f"手记：{segment['note']}")
        lines.append("")
    lines.append(archive.markdown(data, game["my_seat"]))
    lines.extend(claims.markdown(data))
    return "\n".join(lines).rstrip() + "\n"
