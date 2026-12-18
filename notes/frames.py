"""只读 MuMu 前台狼人杀画面。调用一次取一帧，图像不落盘。"""

import json
import os
import re
import struct
import subprocess
from io import BytesIO

from PIL import Image

_MUMU = "/Applications/MuMuPlayer.app/Contents/MacOS"
_TOOL = f"{_MUMU}/mumutool"
_ADB = f"{_MUMU}/MuMuEmulator.app/Contents/MacOS/tools/adb"
_PNG_END = b"\x00\x00\x00\x00IEND\xae\x42\x60\x82"
_NUMBER_HEADER = struct.pack("<4I", 1440, 2560, 1, 1)
# toybox 的 head -c 16 会读走 4096 字节。用 dd 精确取头，再跳过 1536 行像素。
_NUMBER_COMMAND = "screencap | { dd bs=16 count=1 2>/dev/null; tail -c +8847361 | head -c 288000; }"
_GAME_WINDOW = re.compile(rb"mCurrentFocus=Window\{[0-9a-fA-F]+ u[0-9]+ com\.netease\.lrs/[\w.$]+\}")


class FrameError(RuntimeError):
    """可向用户展示的取帧错误。"""


def _run(*args: str) -> bytes:
    # 不继承 ADB_SERVER_SOCKET 等可能把 adb 转向远程服务的设置。
    env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR") if k in os.environ}
    try:
        return subprocess.run(
            args, env=env, check=True, timeout=3, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ).stdout
    except subprocess.TimeoutExpired:
        raise FrameError("读取 MuMu 超时，请检查模拟器是否响应") from None
    except (OSError, subprocess.CalledProcessError):
        raise FrameError("无法读取 MuMu，请检查安装和 ADB 连接") from None


def _device() -> str:
    try:
        instances = json.loads(_run(_TOOL, "info", "all"))["return"]["results"]
        if not isinstance(instances, list) or not all(
            isinstance(item, dict) and isinstance(item.get("state"), str) for item in instances
        ):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise FrameError("无法识别 MuMu 实例信息") from None

    running = [item for item in instances if item["state"] == "running"]
    if len(running) != 1:
        raise FrameError("请只运行一个 MuMu 模拟器实例")
    port = running[0].get("adb_port")
    if type(port) is not int or not 1024 <= port <= 65535:
        raise FrameError("MuMu 的 ADB 端口无效")
    return f"127.0.0.1:{port}"


def _focus(serial: str) -> bytes:
    dump = _run(_ADB, "-s", serial, "shell", "dumpsys", "window")
    lines = [s.strip() for s in dump.splitlines() if s.lstrip().startswith(b"mCurrentFocus=")]
    if len(lines) != 1 or not _GAME_WINDOW.fullmatch(lines[0]):
        raise FrameError("请在 MuMu 中将狼人杀切到前台")
    return lines[0]


def _screencap(*, numbers_only: bool) -> bytes:
    serial = _device()
    reply = _run(_ADB, "connect", serial).strip()
    if reply not in (f"connected to {serial}".encode(), f"already connected to {serial}".encode()):
        raise FrameError("无法连接 MuMu，请检查 ADB 连接")

    before = _focus(serial)
    if numbers_only:
        try:
            data = _run(_ADB, "-s", serial, "exec-out", _NUMBER_COMMAND)
        except FrameError:
            # 仅窄区域命令允许回退，仍须通过取帧后的焦点检查。
            data = b""
    else:
        data = _run(_ADB, "-s", serial, "exec-out", "screencap", "-p")
    if _focus(serial) != before:
        raise FrameError("狼人杀前台窗口已变化，请重试")
    return data


def capture_number_frame() -> Image.Image:
    """仅供号码识别，尽量只取发言标签所在的 50 行，保留原图坐标。"""
    data = _screencap(numbers_only=True)
    if len(data) != 16 + 1440 * 50 * 4 or not data.startswith(_NUMBER_HEADER):
        return capture_frame()

    frame = Image.new("RGB", (1440, 2560))
    with Image.frombytes("RGBA", (1440, 50), data[16:]) as strip:
        frame.paste(strip, (0, 1536))
    return frame


def capture_frame() -> Image.Image:
    """返回独立的竖屏 RGB 图像，无法确认画面归属时抛出 FrameError。"""
    data = _screencap(numbers_only=False)
    # Pillow 的 verify() 遇到 IEND 就停止，单独检查末尾的 CRC。
    if not data.endswith(_PNG_END):
        raise FrameError("MuMu 画面不完整，请重试")
    try:
        with Image.open(BytesIO(data), formats=("PNG",)) as image:
            if image.width >= image.height:
                raise FrameError("目前只支持竖屏，请将 MuMu 切换到竖屏")
            if image.is_animated or image.width * image.height > 16_777_216:
                raise FrameError("MuMu 画面格式或分辨率不受支持")
            image.verify()
        with Image.open(BytesIO(data), formats=("PNG",)) as image:
            return image.convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise FrameError("MuMu 画面损坏，请重试") from None
