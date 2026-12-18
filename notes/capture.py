"""采集线程独占 Engine。状态锁在等待 flush 期间放开。不保留音频。"""

import atexit
import base64
import json
import os
import queue
import subprocess
import threading
import time
import wave
from pathlib import Path

from notes import db, review
from notes.speech import correct_speech as _correct_speech

ROOT = db.ROOT
IDLE_SECONDS = 60
FLUSH_TIMEOUT = 20
STOP_TIMEOUT = 1.5
FRAME_SECONDS = 0.02
IDLE_ERROR = "超过60秒无状态查询，已暂停"
CAPTURE_BIN = ROOT / "capture" / "build" / "Capture.app" / "Contents" / "MacOS" / "Capture"

_session = None
_sessions = []


class Session:
    def __init__(self, game_id, mode):
        self.game_id = game_id
        self.mode = mode
        self.stop = threading.Event()
        self.run = threading.Event()
        self.ready = threading.Event()
        self.done = threading.Event()
        self.commands = queue.Queue()
        self.hold = False
        self.cancel = False
        self.error = None
        self.engine = None
        self.asr = "sherpa"
        self.proc = None
        self.io_q = None
        self.turn = 0
        self.thread = None
        self.last_poll = time.monotonic()
        self.mic_frames = None
        self.game_frames = None
        self.release_lock = threading.Lock()


def current():
    return _session


def touch():
    session = _session
    if session is not None:
        session.last_poll = time.monotonic()


def bind(session):
    global _session
    with db.lock:
        _session = session
        session.last_poll = time.monotonic()


def arm(session):
    session.run.set()


def clear_if(game_id):
    global _session
    review.stop(game_id)
    if _session is not None and _session.game_id == game_id:
        _session = None


def model_dir():
    raw = os.environ.get("NOTES_MODEL_DIR")
    if raw:
        return Path(raw)
    from asr.engine import MODEL_NAME

    return ROOT / ".models" / MODEL_NAME


def begin(game_id, mode):
    session = Session(game_id, mode)
    session.thread = threading.Thread(
        target=_thread_main,
        args=(session,),
        name="notes-capture",
        daemon=True,
    )
    _sessions.append(session)
    session.thread.start()
    if not session.ready.wait(120):
        abort(session)
        raise db.ApiError("采集启动超时")
    if session.error:
        abort(session)
        raise db.ApiError(session.error)
    return session


def abort(session):
    session.cancel = True
    session.stop.set()
    session.run.set()
    close_stdin(session)
    if session.thread is not None and session.thread is not threading.current_thread():
        session.thread.join(timeout=2)
    _release_proc(session)
    with db.lock:
        clear_if(session.game_id)


def _wait_event(session, event, timeout):
    deadline = time.monotonic() + timeout
    while not event.is_set() and not session.done.is_set():
        rem = deadline - time.monotonic()
        if rem <= 0:
            return False
        event.wait(min(rem, 0.05))
    return True


def wait_flush(session, timeout):
    event = threading.Event()
    session.commands.put(("flush", event))
    return _wait_event(session, event, timeout)


def release_game(game_id, timeout):
    with db.lock:
        session = _session if _session is not None and _session.game_id == game_id else None
    if session is not None:
        release_session(session, timeout)


def release_session(session, timeout):
    event = threading.Event()
    session.commands.put(("stop", event))
    session.stop.set()
    close_stdin(session)
    _wait_event(session, event, timeout)
    _release_proc(session)
    if session.thread is not None and session.thread is not threading.current_thread():
        session.thread.join(timeout)


def shutdown_for_tests():
    sessions = list(_sessions)
    for session in sessions:
        session.cancel = True
        session.stop.set()
        session.run.set()
        close_stdin(session)
    for session in sessions:
        if session.thread is not None:
            session.thread.join(timeout=10)
        _release_proc(session)
    with db.lock:
        global _session
        _session = None


def close_stdin(session):
    with session.release_lock:
        proc = session.proc
        if proc is None or proc.stdin is None:
            return
        try:
            if not proc.stdin.closed:
                proc.stdin.close()
        except OSError:
            pass


def _release_proc(session):
    with session.release_lock:
        proc = session.proc
        if proc is None:
            return
        session.proc = None
    try:
        if proc.stdin is not None and not proc.stdin.closed:
            proc.stdin.close()
    except OSError:
        pass
    try:
        proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass
    for pipe in (proc.stdout, proc.stderr):
        if pipe is not None:
            try:
                pipe.close()
            except OSError:
                pass


def _thread_main(session):
    try:
        _prepare(session)
        session.ready.set()
        if not session.run.wait(120):
            return
        if session.error or session.cancel or session.stop.is_set():
            return
        if session.mode == "demo":
            _demo_loop(session)
        else:
            _live_loop(session)
    except Exception:
        session.error = session.error or "采集启动失败"
        session.ready.set()
        try:
            _complete(session, db.CRASH_ERROR)
        except Exception:
            pass
    finally:
        _release_waiters(session)
        _release_proc(session)
        session.engine = session.io_q = None
        session.done.set()


def _prepare(session):
    if session.mode == "live":
        if not CAPTURE_BIN.is_file():
            session.error = "采集程序不存在"
            return
        try:
            session.proc = subprocess.Popen(
                [str(CAPTURE_BIN), "run"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
        except OSError:
            session.error = "采集启动失败"
            return
        session.io_q = queue.Queue(maxsize=2000)  # 两路各 20 秒，避免复听阻塞时无限积压。
        threading.Thread(target=_read_stdout, args=(session,), daemon=True).start()
        threading.Thread(target=_read_stderr, args=(session,), daemon=True).start()
        # 冷启动的失败进程可能超过 1 秒才退出，探测窗口内一旦退出就按退出码失败。
        deadline = time.monotonic() + 2.0
        code = None
        while time.monotonic() < deadline:
            code = session.proc.poll()
            if code is not None:
                break
            time.sleep(0.02)
        if code is not None:
            session.error = _exit_error(code)
            _release_proc(session)
            return
    path = model_dir()
    if not path.is_dir():
        session.error = "模型目录不存在"
        _release_proc(session)
        return
    if session.mode == "demo":
        mic = path / "test_wavs" / "0.wav"
        game = path / "test_wavs" / "1.wav"
        if not mic.is_file() or not game.is_file():
            session.error = "缺少测试音频"
            return
        session.mic_frames = _wav_frames(mic)
        session.game_frames = _wav_frames(game)
        if not session.mic_frames or not session.game_frames:
            session.error = "缺少测试音频"
            return
    try:
        _load_engine(session, path)
    except ValueError as exc:
        session.error = str(exc)
        _release_proc(session)
        return
    except Exception:
        session.error = "采集启动失败"
        _release_proc(session)
        return
    if session.mode == "live" and session.proc is not None:
        code = session.proc.poll()
        if code is not None:
            session.error = _exit_error(code)
            _release_proc(session)
            return
    if session.cancel or session.stop.is_set():
        session.error = session.error or "已取消"
        _release_proc(session)


def _load_engine(session, path):
    from asr.engine import Engine

    session.engine = Engine(path)
    if session.mode == "live":
        try:
            from asr.para import Paraformer
            session.engine.refiner = Paraformer(ROOT / ".models" / "para")
            session.asr = "ready"
        except Exception:
            session.asr = "sherpa"


def _enqueue(session, packet):
    while not session.stop.is_set() and not session.done.is_set():
        try:
            session.io_q.put(packet, timeout=0.1)
            return
        except queue.Full:
            continue


def _read_stdout(session):
    try:
        stream = session.proc.stdout
        while True:
            turn = None if session.hold else session.turn
            line = stream.readline()
            if not line:
                break
            if turn is not None and not session.hold:
                _enqueue(session, (turn, line))
    except Exception:
        pass
    finally:
        try:
            _enqueue(session, None)
        except Exception:
            pass


def _read_stderr(session):
    """正常诊断只排空，不写入 error。"""
    try:
        proc = session.proc
        if proc is None or proc.stderr is None:
            return
        for _line in iter(proc.stderr.readline, b""):
            pass
    except Exception:
        pass


def _live_loop(session):
    while True:
        if _service_commands(session):
            return
        if session.hold:
            time.sleep(0.01)
            continue
        if _idle(session):
            close_stdin(session)
            _complete(session, IDLE_ERROR)
            return
        try:
            packet = session.io_q.get(timeout=0.2)
        except queue.Empty:
            continue
        if packet is None:
            if session.stop.is_set():
                _flush_publish(session)
                return
            code = None
            proc = session.proc
            if proc is not None:
                code = proc.poll()
            _complete(session, _exit_error(code))
            return
        turn, line = packet
        if turn != session.turn or session.hold or session.stop.is_set():
            continue
        frame = _parse_line(line)
        if frame is None or not _allow(session, frame.get("source")):
            continue
        _feed_frame(session, frame)


def _demo_loop(session):
    mic = session.mic_frames
    game = session.game_frames
    total = max(len(mic), len(game))
    index = 0
    phase = "mic"
    next_tick = None
    while index < total:
        if _service_commands(session):
            return
        if session.hold:
            next_tick = None
            time.sleep(0.01)
            continue
        if next_tick is None:
            next_tick = time.monotonic()
        if phase == "mic":
            if index < len(mic):
                _feed_pcm(session, "mic", index * 20, mic[index])
            phase = "game"
            continue
        if index < len(game) and _allow(session, "game"):
            _feed_pcm(session, "game", index * 20, game[index])
        index += 1
        phase = "mic"
        next_tick += FRAME_SECONDS
        remaining = next_tick - time.monotonic()
        if remaining > 0:
            if session.stop.wait(remaining):
                _service_commands(session)
                return
        elif remaining < -0.2:
            next_tick = time.monotonic()
    if _service_commands(session):
        return
    _complete(session, "")


def _service_commands(session):
    while True:
        try:
            kind, event = session.commands.get_nowait()
        except queue.Empty:
            return False
        if kind == "flush":
            _flush_publish(session)
            # 结清旧流再换段。积压和跨边界读入的帧不能归到下一位发言人。
            session.turn += 1
            event.set()
            continue
        if kind == "stop":
            _flush_publish(session)
            event.set()
            return True
        event.set()
    return False


def _idle(session):
    return session.mode == "live" and time.monotonic() - session.last_poll > IDLE_SECONDS


def _allowed_source(session, game, source):
    if not game or game["status"] != "live":
        return False
    seat = game["selected_seat"]
    if source == "game":
        return seat is not None
    return source == "mic" and (session.mode == "demo" or seat is None or seat == game["my_seat"])


def _allow(session, source):
    with db.lock:
        return _allowed_source(session, db.get_game(db.connect(), session.game_id), source)


def _feed_pcm(session, source, ts_ms, pcm):
    if session.engine is None or not _allow(session, source):
        return
    _feed_frame(
        session,
        {
            "source": source,
            "ts_ms": ts_ms,
            "pcm": base64.b64encode(pcm).decode("ascii"),
        },
    )


def _feed_frame(session, frame):
    if session.engine is None:
        return
    try:
        events = session.engine.feed(frame)
    except ValueError:
        return
    publish(session, events)


def _flush_publish(session):
    if session.engine is None:
        return
    try:
        events = session.engine.flush()
    except Exception:
        if session.hold:
            # 换人时无法清空旧流，让采集线程走异常暂停，禁止沿用残留的识别状态。
            session.engine = None
            raise
        return
    publish(session, events)


def publish(session, events):
    if not events:
        return
    with db.lock:
        conn = db.connect()
        game = db.get_game(conn, session.game_id)
        if not game or game["status"] != "live" or session is not current():
            return
        interim = db.interims.setdefault(session.game_id, {"mic": "", "game": ""})
        finals = []
        for event in events:
            pcm = event.pop("review_pcm", None)
            source = event["source"]
            if not _allowed_source(session, game, source):
                continue
            raw = event.get("text") or ""
            text = _correct_speech(raw) if session.mode == "live" else raw
            if event.get("final"):
                if session.mode == "live":
                    session.asr = event.get("asr", "sherpa")
                finals.append((source, text, raw, session.asr, pcm))
                interim[source] = ""
            else:
                interim[source] = text
        if not finals:
            return
        jobs = []
        with db.transaction(conn):
            for source, text, raw, backend, pcm in finals:
                original = (backend, raw) if session.mode == "live" else None
                ids = db.append_final(conn, session.game_id, source, text, original=original)
                if pcm and original:
                    jobs.append((source, ids, pcm))
        for source, ids, pcm in jobs:
            review.enqueue(session, game, source, ids, pcm)


def _complete(session, error):
    _flush_publish(session)
    with db.lock:
        if session.stop.is_set():
            return
        conn = db.connect()
        changed = False
        with db.transaction(conn):
            game = db.get_game(conn, session.game_id)
            if game is not None and game["status"] == "live":
                db.close_open(conn, session.game_id, db.now_ms())
                conn.execute(
                    "UPDATE games SET status='paused', error=? WHERE id=?",
                    (error, session.game_id),
                )
                changed = True
        if changed:
            db.interims.pop(session.game_id, None)
            clear_if(session.game_id)


def _release_waiters(session):
    while True:
        try:
            _kind, event = session.commands.get_nowait()
        except queue.Empty:
            return
        event.set()


def _parse_line(line):
    try:
        frame = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(frame, dict):
        return None
    return frame


def _wav_frames(path):
    with wave.open(str(path)) as handle:
        raw = handle.readframes(handle.getnframes())
    width = 640
    return [raw[index : index + width] for index in range(0, len(raw) - len(raw) % width, width)]


def _exit_error(code):
    if code == 2:
        return "麦克风或系统音频权限被拒绝"
    if code == 3:
        return "未找到游戏进程"
    if code == 4:
        return "无法建立采集时钟"
    if code is None:
        return "采集进程退出"
    return f"采集进程退出 {code}"


def _on_exit():
    session = _session
    if session is None:
        return
    try:
        release_session(session, 1)
    except Exception:
        _release_proc(session)


atexit.register(_on_exit)
