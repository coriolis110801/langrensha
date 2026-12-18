"""单进程按请求读取一帧。状态变更与人工操作共用动作锁。"""

import base64
import secrets
import threading
import time
from copy import deepcopy
from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image

from notes import capture, db, frames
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
    return game["day"], game["round"], game["status"], audio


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


class Vision:
    def __init__(self, action_lock, select):
        self._lock = action_lock
        self._select = select
        self._current = None
        self._gate = threading.Lock()
        self._busy = False

    def _clear(self):
        old, self._current = self._current, None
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
            elif op in {"select", "pause", "next_round", "next_day"}:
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
        if op not in ("number", "preview", "calibrate", "tick", "reuse", "disable"):
            raise db.ApiError("未知操作")
        if type(gid) is not int or gid <= 0:
            raise db.ApiError("game_id 无效")
        if op not in ("number", "preview") and not isinstance(payload.get("token"), str):
            raise db.ApiError("缺少识别凭证")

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
            game = _latest(conn, state.game_id)
            self._check(state, game)
            return game

        with self._lock:
            if self._current is not state or state.detector is None:
                raise _expired()
            if before != state.snapshot:
                # 取帧时用户刚启动音频。消费序号但不采纳启动前的帧。
                with db.lock:
                    seat = guard(db.connect())["selected_seat"]
                score, warning = None, "采集已开始，已忽略启动前的画面"
            else:
                self._select(state.game_id, seat, guard=guard)
                state.detector = detector
            return {"seq": state.seq, "seat": seat, "score": score, "warning": warning}
