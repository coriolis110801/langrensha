"""单进程按请求读取一帧。状态变更与人工操作共用动作锁。"""

import base64
import secrets
import threading
import time
from copy import deepcopy
from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image

from notes import ballots, board_reader, boards, capture, db, frames, phases, timeline
from notes.number import NumberDetector
from notes.speaker import Detector

_PREVIEW_SECONDS = 300


def _expired():
    return db.ApiError("自动识别已失效或暂停，请重新开启", 409)


def _latest(conn, game_id):
    game = db.latest_game(conn)
    if not game or game["id"] != game_id or game["status"] == "stopped":
        raise db.ApiError("只能识别最新且未结束的对局", 409)
    return game


def _snapshot(game):
    audio = capture.current() if game["status"] == "live" else None
    return game["day"], game["round"], game["status"], audio, game["phase"]


@dataclass
class _Session:
    game_id: int
    snapshot: tuple
    token: str = field(default_factory=secrets.token_urlsafe)
    image: Image.Image | None = None
    expires: float = 0
    timer: threading.Timer | None = None
    template: Detector | NumberDetector | None = None
    detector: Detector | NumberDetector | None = None
    seq: int = 0
    reading: phases.PhaseReading = phases.PhaseReading(None, None)
    limits: dict = field(default_factory=dict)
    speech_epoch: int = 0
    board_candidate: str | None = None
    board_epoch: int = 0


class Vision:
    def __init__(self, action_lock, select):
        self._lock = action_lock
        self._select = select
        self._current = None
        self._gate = threading.Lock()
        self._inspect_gate = threading.Lock()
        self._busy = False

    def _clear(self):
        old, self._current = self._current, None
        if old and isinstance(old.detector, NumberDetector):
            with db.lock:
                timeline.close(db.connect(), old.game_id, db.now_ms())
        if old and old.timer:
            old.timer.cancel()
        if old and old.image is not None:
            old.image.close()

    def _expire(self, token):
        with self._lock:
            if self._current and self._current.token == token:
                self._clear()

    def _suspend(self):
        if self._current.template is None:
            self._clear()
        else:
            self._current.detector = None

    def after_action(self, op, game_id):
        """人工操作首次成功后调用，幂等重放不会再次打断识别。"""
        state = self._current
        if not state:
            return
        if op == "new_game":
            self._clear()
        elif state.game_id == game_id:
            if op == "stop":
                self._clear()
            elif op == "set_board":
                # 手改或恢复自动后，丢弃上一帧和正在锁外读取的板名。
                state.board_candidate = None
                state.board_epoch += 1
            elif op in {"select", "pause", "next_round", "next_day", "set_context"}:
                self._suspend()
            elif op in {"start", "resume", "start_demo"} and state.detector:
                with db.lock:
                    game = _latest(db.connect(), game_id)
                    if game["status"] == "live" and state.snapshot[2] != "live":
                        state.snapshot = _snapshot(game)
                    else:
                        self._suspend()

    def _activate(self, game_id, snapshot, template):
        self._clear()
        self._current = _Session(game_id, snapshot, template=template, detector=deepcopy(template))
        if isinstance(template, NumberDetector):
            with db.lock:
                self._current.limits = timeline.boundaries(db.connect(), game_id)
        return {"token": self._current.token}

    def _check(self, state, game):
        if self._current is not state:
            raise _expired()
        if state.snapshot != _snapshot(game):
            self._suspend()
            raise _expired()

    def handle(self, payload):
        if not isinstance(payload, dict):
            raise db.ApiError("请求体须为 JSON 对象")
        op, gid = payload.get("op"), payload.get("game_id")
        if op not in ("number", "preview", "calibrate", "tick", "inspect", "reuse", "disable"):
            raise db.ApiError("未知操作")
        if type(gid) is not int or gid <= 0:
            raise db.ApiError("game_id 无效")
        if op not in ("number", "preview") and not isinstance(payload.get("token"), str):
            raise db.ApiError("缺少识别凭证")

        if op == "inspect":
            if not self._inspect_gate.acquire(blocking=False):
                raise db.ApiError("正在识别当前阶段", 409)
            try:
                return self._inspect(gid, payload["token"])
            finally:
                self._inspect_gate.release()
        if op == "disable":
            return self._run(payload, op, gid)
        # 在等待动作锁前拦截并发请求，包括另一帧正在等待 flush 的情形。
        with self._gate:
            if self._busy:
                raise db.ApiError("正在识别，请等待上次请求完成", 409)
            self._busy = True
        try:
            return self._run(payload, op, gid)
        finally:
            with self._gate:
                self._busy = False

    def _run(self, payload, op, gid):
        with self._lock:
            with db.lock:
                game = _latest(db.connect(), gid)
                snapshot = _snapshot(game)
            if op == "number":
                try:
                    template = NumberDetector()
                except ValueError as exc:
                    raise db.ApiError(str(exc), 503) from None
                return self._activate(gid, snapshot, template)
            if op == "preview":
                self._clear()
                state = self._current = _Session(gid, snapshot)
            else:
                state = self._current
                if not state or state.game_id != gid or state.token != payload["token"]:
                    raise _expired()
                if state.image is not None and time.monotonic() >= state.expires:
                    self._clear()
                    raise _expired()
                if op == "disable":
                    self._clear()
                    return {}
                if state.snapshot != snapshot:
                    self._suspend()
                    if op != "reuse":
                        raise _expired()
                if op == "reuse":
                    if state.template is None or state.detector is not None:
                        raise _expired()
                    return self._activate(gid, snapshot, state.template)
                if op == "calibrate":
                    if state.image is None:
                        raise _expired()
                    try:
                        template = Detector(state.image, payload.get("points"),
                                            payload.get("active"), payload.get("size"))
                    except ValueError as exc:
                        raise db.ApiError(str(exc)) from None
                    return self._activate(gid, snapshot, template)
                if state.detector is None:
                    raise _expired()
                seq = payload.get("seq")
                if type(seq) is not int:
                    raise db.ApiError("seq 须为整数")
                if seq != state.seq + 1:
                    raise db.ApiError("识别序号重复或不连续", 409)
                state.seq = seq
                detector = deepcopy(state.detector)
        if op == "preview":
            return self._preview(state)
        return self._tick(state, snapshot, detector)

    def _preview(self, state):
        try:
            image = frames.capture_frame()
        except frames.FrameError as exc:
            self._expire(state.token)
            raise db.ApiError(str(exc), 503) from None
        try:
            with BytesIO() as buf:
                image.save(buf, format="PNG")
                data = base64.b64encode(buf.getbuffer()).decode("ascii")
            with self._lock, db.lock:
                self._check(state, _latest(db.connect(), state.game_id))
                state.image = image
                state.expires = time.monotonic() + _PREVIEW_SECONDS
                state.timer = threading.Timer(_PREVIEW_SECONDS, self._expire, (state.token,))
                state.timer.daemon = True
                state.timer.start()
                return {"token": state.token, "image": "data:image/png;base64," + data}
        finally:
            if state.image is None:
                image.close()

    def _guard(self, state, conn):
        if self._current is not state or state.detector is None:
            raise _expired()
        game = _latest(conn, state.game_id)
        self._check(state, game)
        return game

    def _inspect(self, gid, token):
        with self._lock, db.lock:
            state = self._current
            if (not state or state.game_id != gid or state.token != token
                    or not isinstance(state.detector, NumberDetector)):
                raise _expired()
            self._guard(state, db.connect())
            before = state.snapshot, state.speech_epoch
            board_epoch = state.board_epoch
            read_board = boards.get(db.connect(), gid)["source"] == "unknown"

        board = None
        reading = phases.PhaseReading(None, None)
        votes, warnings = (), []
        try:
            with frames.capture_frame() as image:
                observed_ms = db.now_ms()
                try:
                    reading = phases.read_phase(image)
                except ValueError as exc:
                    warnings.append(str(exc))
                try:
                    votes = ballots.read_ballots(image)
                except ValueError as exc:
                    warnings.append(str(exc))
                if read_board:
                    board = board_reader.read_board(image)
        except frames.FrameError as exc:
            warnings.append(str(exc))

        def guard(conn):
            return self._guard(state, conn)

        with self._lock:
            with db.lock:
                game = guard(db.connect())
            if before != (state.snapshot, state.speech_epoch):
                state.board_candidate = None
                return {"warning": "发言或采集状态已变化，已忽略旧画面"}
            if board_epoch != state.board_epoch:
                board = None
            old = timeline.Context.current(game)
            day = reading.day if reading.day == state.reading.day else None
            phase = reading.phase if reading.phase == state.reading.phase else None
            if reading.day is not None and reading.day < old.day:
                day = phase = None
            elif reading.day is not None and reading.day != old.day and day is None:
                phase = None
            seat = game["selected_seat"]
            ctx = old.advance(day, phase, speaking=seat is not None)
            correcting = not old.known and ctx.day > old.day
            if ctx.phase not in timeline.SPEECH and (phase or ctx.day != old.day):
                seat = None

            def record(conn, now):
                if board and board == state.board_candidate:
                    boards.confirm(conn, gid, board)
                if correcting:
                    timeline.correct_day(conn, gid, ctx.day, state.limits)
                if seat is None:
                    timeline.close(conn, gid, now)
                if votes:
                    timeline.save_ballots(conn, gid, votes, {
                        "day": ctx.day if ctx.known else None, "round": ctx.round,
                        "phase": ctx.phase, "observed_ms": observed_ms,
                        "current_day": day, "current_banner": phase,
                    })

            updated = self._select(gid, seat, guard=guard, context=ctx, record=record)
            state.board_candidate = board
            state.reading = reading
            state.snapshot = _snapshot(updated)
            if ctx.phase != old.phase or (ctx.day != old.day and not correcting):
                state.detector = deepcopy(state.template)
            return {"day": ctx.day, "round": ctx.round, "phase": ctx.phase,
                    "warning": "；".join(warnings)}

    def _tick(self, state, before, detector):
        warning = ""
        try:
            if isinstance(detector, NumberDetector):
                image = frames.capture_number_frame()
            else:
                image = frames.capture_frame()
            try:
                seat, score = detector.update(image)
            finally:
                image.close()
        except (frames.FrameError, ValueError) as exc:
            seat = score = None
            warning = str(exc)
            detector = deepcopy(state.template)

        def guard(conn):
            return self._guard(state, conn)

        with self._lock:
            if self._current is not state or state.detector is None:
                raise _expired()
            if before != state.snapshot:
                # 启动音频或慢通道已切换阶段。消费序号但不采纳此前的帧。
                with db.lock:
                    seat = guard(db.connect())["selected_seat"]
                score, warning = None, "采集或阶段已变化，已忽略旧画面"
            elif isinstance(detector, NumberDetector):
                with db.lock:
                    game = guard(db.connect())
                old = timeline.Context.current(game)
                ctx = old.advance(phase=detector.confirmed_kind)

                def record(conn, now):
                    if warning:
                        timeline.close(conn, state.game_id)
                    else:
                        timeline.observe(conn, state.game_id, ctx, seat, now)

                changed = seat is not None and (seat != game["selected_seat"] or ctx != old)
                updated = self._select(state.game_id, seat, guard=guard, context=ctx,
                                       record=record if seat or game["selected_seat"] else None)
                if changed:
                    state.speech_epoch += 1
                    state.reading = phases.PhaseReading(state.reading.day, None)
                state.snapshot = _snapshot(updated)
                state.detector = detector
            else:
                self._select(state.game_id, seat, guard=guard)
                state.detector = detector
            return {"seq": state.seq, "seat": seat, "score": score, "warning": warning}
