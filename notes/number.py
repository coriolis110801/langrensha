"""在内存中从竖屏「【N号】发言中」标签读取座号。"""

from io import BytesIO
from math import isclose
import os
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageOps

# 1440×2560 基准下，号、发、言、中相对右括号左边缘的偏移、宽度及 6×6 白色覆盖度。
_GLYPHS = (
    (-51, 45, "288980809017409a7171b82460606060606020d66060602907393939b10c000028808700"),
    (53, 48, "006b48485c1847c6c3a3988e0004cb60601c006cc728a71c6a832bcd830028448b2c788c"),
    (107, 47, "000044580000718e8e8e8e7500808080800c00606060600c20a3555599201cb08080a41c"),
    (162, 43, "000054400000ae71a79a71aeb600604900b6db80b0a480db280060490028000054400000"),
)


def _matches(mask, origin, spans):
    for (x, end), (offset, width, sample) in zip(spans, _GLYPHS):
        if abs(x - origin - offset) > 5 or abs(end - x - width) > 5:
            return False
        glyph = Image.fromarray(mask[:, x:end].astype("uint8") * 255)
        cells = glyph.resize((6, 6), Image.Resampling.BOX).tobytes()
        if sum(abs(a - b) for a, b in zip(cells, bytes.fromhex(sample))) > 36 * 34:
            return False
    return True


def _digits(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask.any(0), False])).reshape(-1, 2)

    def bracket(i):
        x, end = edges[i]
        return 12 <= end - x <= 19 and mask[:, x:end].sum(0).max() >= 42

    # i 指向右括号。按「左括号、1 或 2 个数字、号、右括号、发、言、中」核对连续白列。
    found = None
    for i in range(3, len(edges) - 3):
        if not bracket(i):
            continue
        right = edges[i, 0]
        for count, spacing in ((1, 103), (2, 133)):
            left = i - count - 2
            if left < 0 or not bracket(left) or abs(right - edges[left, 0] - spacing) > 6:
                continue
            spans = edges[left + 1:i - 1]
            if any(not 8 <= end - x <= 29 or mask[:, x:end].any(1).sum() < 26
                   for x, end in spans):
                continue
            if not _matches(mask, right, edges[[i - 1, i + 1, i + 2, i + 3]]):
                continue
            if found is not None:
                return None
            found = mask[:, edges[left, 1]:edges[i - 1, 0]], count
    return found


def _tesseract():
    # macOS 从 Finder 启动时，PATH 里可能没有 Homebrew。
    path = os.pathsep.join((os.environ.get("PATH", os.defpath), "/usr/local/bin", "/opt/homebrew/bin"))
    exe = shutil.which("tesseract", path=path)
    if not exe:
        raise ValueError("未找到 Tesseract，请安装后再开启号码识别")
    return exe


def _recognize(exe, digits, count):
    crop = Image.fromarray((~digits).astype("uint8") * 255)
    padded = ImageOps.expand(crop.resize((crop.width * 3, 150)), 24, fill=255)
    buf = BytesIO()
    padded.save(buf, "PNG")
    # 单独的 1 有时被行识别忽略，空结果才按单词重读。
    for mode in ("7", "8") if count == 1 else ("7",):
        try:
            result = subprocess.run(
                [exe, "stdin", "stdout", "-l", "eng", "--psm", mode,
                 "-c", "tessedit_char_whitelist=0123456789"],
                input=buf.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=2, check=True,
            ).stdout.strip()
        except subprocess.TimeoutExpired:
            raise ValueError("号码识别超时，请重试") from None
        except (OSError, subprocess.CalledProcessError):
            raise ValueError("号码识别失败，请检查 Tesseract 和英文语言包") from None
        if result:
            if len(result) == count and result.isdigit() and not result.startswith(b"0"):
                seat = int(result)
                return seat if seat <= 12 else None
            return None
    return None


def read_number(image: Image.Image) -> int | None:
    """只返回完整发言标签中的 1–12 号，无法确认时返回 None。"""
    if not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("请提供有效的 RGB 画面")
    if not isclose(image.width / image.height, 1440 / 2560, rel_tol=0.01):
        return None
    exe = _tesseract()
    w, h = image.size
    box = (350 * w / 1440, 1536 * h / 2560, 1100 * w / 1440, 1586 * h / 2560)
    try:
        strip = image.resize((750, 50), Image.Resampling.LANCZOS, box=box)
    except (OSError, ValueError):
        raise ValueError("无法读取画面，请重试") from None
    candidate = _digits(np.asarray(strip).min(axis=2) > 190)
    return _recognize(exe, *candidate) if candidate else None


class NumberDetector:
    def __init__(self):
        _tesseract()
        self._previous = None

    def update(self, image: Image.Image) -> tuple[int | None, None]:
        """连续两帧读到同一号码才确认，空帧或异常立即打断。"""
        previous, self._previous = self._previous, None
        seat = self._previous = read_number(image)
        return (seat if seat == previous else None), None
