"""在内存中从竖屏普通、警上或出局发言标签读取座号。"""

from hashlib import sha256
from io import BytesIO
from math import isclose
import os
import shutil
import subprocess
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

# 1440×2560 基准下，号、发、言、中相对右括号左边缘的偏移、宽度及 6×6 白色覆盖度。
_GLYPHS = (
    (-51, 45, "288980809017409a7171b82460606060606020d66060602907393939b10c000028808700"),
    (53, 48, "006b48485c1847c6c3a3988e0004cb60601c006cc728a71c6a832bcd830028448b2c788c"),
    (107, 47, "000044580000718e8e8e8e7500808080800c00606060600c20a3555599201cb08080a41c"),
    (162, 43, "000054400000ae71a79a71aeb600604900b6db80b0a480db280060490028000054400000"),
)
# 「警上」和「出局」都占 106 像素，后续「发言中」沿用原字形。
_SHIFTED_SUFFIX = tuple((offset + 106, width, sample) for offset, width, sample in _GLYPHS[1:])
_ELECTION_GLYPHS = (
    _GLYPHS[0],
    (53, 48, "688c90588860a38a836e9544485888685874489f9f9f9f5c008e8e8e8e1c009440407c38"),
    (107, 47, "00007b1c0000000092200000000092ab9f50000092200000000092200000808080808080"),
    *_SHIFTED_SUFFIX,
)
_ELIMINATION_GLYPHS = (
    _GLYPHS[0],
    (56, 42, "370e405f00449224496d00b680a8bbc89f9fa400496d0089df1c5d7d1cbe8080808080c4"),
    (106, 46, "288d8080805040ae7171718040b66c60606058697060299795309c526d8e581250206d83"),
    *_SHIFTED_SUFFIX,
)
_LABELS = (("day", _GLYPHS), ("election", _ELECTION_GLYPHS), ("last_words", _ELIMINATION_GLYPHS))


def _matches(mask, edges, i, glyphs):
    if i + len(glyphs) > len(edges):
        return False
    origin = edges[i, 0]
    for j, (offset, width, sample) in enumerate(glyphs):
        # 「号」紧靠右括号左侧，剩余字形依次在右侧。
        x, end = edges[i - 1 if j == 0 else i + j]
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

    # i 指向右括号。普通、警上、出局分别按完整标签核验。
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
            kind = next((kind for kind, glyphs in _LABELS if _matches(mask, edges, i, glyphs)), None)
            if kind is None:
                continue
            if found is not None:
                return None
            found = mask[:, edges[left, 1]:edges[i - 1, 0]], count, kind
    return found


def _tesseract():
    # macOS 从 Finder 启动时，PATH 里可能没有 Homebrew。
    path = os.pathsep.join((os.environ.get("PATH", os.defpath), "/usr/local/bin", "/opt/homebrew/bin"))
    exe = shutil.which("tesseract", path=path)
    if not exe:
        raise ValueError("未找到 Tesseract，请安装后再开启号码识别")
    return exe


def recognize_digits(digits, count, *, exe=None):
    """读取已分割的黑白数字掩码。True 表示笔画，核对位数后返回正整数。"""
    exe = exe or _tesseract()
    crop = Image.fromarray((~digits).astype("uint8") * 255)
    padded = ImageOps.expand(crop.resize((round(150 * crop.width / crop.height), 150)), 24, fill=255)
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
                return int(result)
            return None
    return None


def _recognize(exe, digits, count):
    seat = recognize_digits(digits, count, exe=exe)
    return seat if seat is not None and seat <= 12 else None


def _read_label(image: Image.Image, *, recognize=None) -> tuple[int, str] | None:
    if not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("请提供有效的 RGB 画面")
    if not isclose(image.width / image.height, 1440 / 2560, rel_tol=0.01):
        return None
    exe = _tesseract()
    w, h = image.size
    # 双位警上标签的左括号可在 x=333，保留整段横向余量及原始字距。
    left, right = 250, 1100
    box = (left * w / 1440, 1536 * h / 2560, right * w / 1440, 1586 * h / 2560)
    try:
        strip = image.resize((right - left, 50), Image.Resampling.LANCZOS, box=box)
    except (OSError, ValueError):
        raise ValueError("无法读取画面，请重试") from None
    candidate = _digits(np.asarray(strip).min(axis=2) > 190)
    if candidate is None:
        return None
    digits, count, kind = candidate
    seat = _recognize(exe, digits, count) if recognize is None else recognize(exe, digits, count, kind)
    return (seat, kind) if seat is not None else None


def read_number(image: Image.Image) -> int | None:
    """只返回完整发言标签中的 1–12 号，无法确认时返回 None。"""
    label = _read_label(image)
    return label[0] if label else None


class NumberDetector:
    def __init__(self):
        _tesseract()
        self._previous = None
        self._last_update = None
        self._ocr = None
        self.confirmed_kind: str | None = None

    def update(self, image: Image.Image) -> tuple[int | None, None]:
        """连续两帧同号且同类才确认，空帧、异常或间隔超过 1.5 秒立即打断。"""
        self.confirmed_kind = None
        now = monotonic()
        previous, self._previous = self._previous, None
        # 先清空，缺字、空帧和异常均不能把上次确认带到下一帧。
        cached, self._ocr = self._ocr, None
        if self._last_update is not None and now - self._last_update > 1.5:
            previous = cached = None
        self._last_update = now

        def recognize(exe, digits, count, kind):
            key = (kind, count, digits.shape, sha256(digits.tobytes()).digest())
            same = cached is not None and key == cached[0]
            if same and cached[1] is not None and now < cached[1]:
                self._ocr = cached  # 命中时不延长有效期。
                return previous[0]
            seat = _recognize(exe, digits, count)
            if seat is not None:
                # 新掩码先做两次独立 OCR，确认后每秒重验。
                confirmed = same and previous == (seat, kind)
                self._ocr = (key, now + 1.0 if confirmed else None)
            return seat

        label = self._previous = _read_label(image, recognize=recognize)
        if label is None or label != previous:
            return None, None
        seat, self.confirmed_kind = label
        return seat, None
