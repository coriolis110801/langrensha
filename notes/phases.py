"""读当前阶段横幅和天数。发言标签另由 NumberDetector 双帧确认。"""

from dataclasses import dataclass
from math import isclose
import re
from unicodedata import normalize

import numpy as np
from PIL import Image

from notes.local_ocr import TextBox, recognize_text
from notes.number import recognize_digits


@dataclass(frozen=True)
class PhaseReading:
    day: int | None
    phase: str | None


_BANNERS = {
    "警长投票": "sheriff_vote",
    "投票选警长": "sheriff_vote",
    "放逐投票": "exile_vote",
    "投票放逐": "exile_vote",
    "等待行动": "waiting",
    "天黑请闭眼": "night",
    "夜间": "night",
}


def _compact(text: str) -> str:
    return normalize("NFKC", text).replace(" ", "").replace("\t", "")


def parse_banner(text: str) -> str | None:
    """只接受白名单整行。倒计时须跟在合法横幅之后。"""
    label = re.sub(r"(?:\.{2,}|⋯+)?[0-9]{1,3}秒\Z", "", _compact(text))
    if label == "投票中":
        return "voting"
    return _BANNERS.get(label.removesuffix("中"))


def parse_day(text: str) -> int | None:
    """只解析完整的第 N 天，裸数字还须核实颜色、大小和位置。"""
    match = re.fullmatch(r"第([1-9][0-9]?)天", _compact(text))
    return int(match[1]) if match else None


def _line(boxes: tuple[TextBox, ...], width: int, height: int) -> str:
    """合并同一行被拆开的文字，拒绝多行、偏到一边或过小的消息。"""
    if not boxes:
        return ""
    ordered = sorted(boxes, key=lambda box: box.left)
    if (abs(ordered[0].left + ordered[-1].right - width) > width * 0.4
            or max(box.bottom - box.top for box in ordered) < 30
            or any(abs(box.top + box.bottom - height) > height * 0.55 for box in ordered)
            or max(box.top for box in ordered) >= min(box.bottom for box in ordered)):
        return ""
    return "".join(box.text for box in ordered)


def _gold_digits(header: Image.Image):
    # 1440×2560 观战布局，数字位于「第」「天」之间，避开外围金框。
    rgb = np.asarray(header.crop((79, 34, 198, 185)), dtype=np.int16)
    red, green, blue = np.moveaxis(rgb, -1, 0)
    gold = (red >= 205) & (green >= 130) & (red - blue >= 85) & (green - blue >= 55)
    spans = np.flatnonzero(np.diff(np.r_[False, gold.sum(0) >= 4, False])).reshape(-1, 2)
    if len(spans) not in (1, 2):
        return None
    left, right = spans[0, 0], spans[-1, 1]
    if left == 0 or right == gold.shape[1] or abs(left + right - gold.shape[1]) > 40:
        return None
    rows = np.flatnonzero(gold[:, left:right].sum(1) >= 3)
    if not len(rows) or rows[-1] - rows[0] < 60 or rows[0] == 0 or rows[-1] == len(gold) - 1:
        return None
    for start, end in spans:
        if end - start < 12 or gold[:, start:end].any(1).sum() < 60:
            return None
    return gold[rows[0]:rows[-1] + 1, left:right], len(spans)


def _read_day(header, boxes, line) -> int | None:
    day = parse_day(line)
    if day is not None:
        return day
    # Vision 可能漏掉孤立的一个数字。只在其余文字与天数位置相符时补读。
    # 细长的 1 在合成图上有时被 Vision 读成右括号，交给数字 OCR 复核。
    if boxes and line not in ("第", "天", "第天", "]", "第]天") and not re.fullmatch(
            r"[1-9][0-9]?", line):
        return None
    candidate = _gold_digits(header)
    if candidate is None:
        return None
    if line.isdigit():
        if (len(boxes) != 1 or abs(boxes[0].left + boxes[0].right - header.width) > 50
                or boxes[0].bottom - boxes[0].top < 55 or len(line) != candidate[1]):
            return None
        return int(line)
    return recognize_digits(*candidate)


def _crop(image: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    left, top, right, bottom = box
    # 先裁后缩，缩放滤波也不会带入历史消息区的像素。
    w, h = image.size
    region = image.crop((round(left * w / 1440), round(top * h / 2560),
                         round(right * w / 1440), round(bottom * h / 2560)))
    return region.resize((right - left, bottom - top), Image.Resampling.LANCZOS)


def read_phase(image: Image.Image) -> PhaseReading:
    """从竖屏 RGB 图独立读取当前天数和横幅，不沿用上一帧结果。"""
    if not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("请提供有效的 RGB 画面")
    if not isclose(image.width / image.height, 1440 / 2560, rel_tol=0.01):
        return PhaseReading(None, None)
    with _crop(image, (580, 0, 855, 207)) as header:
        boxes = recognize_text(header)
        line = _compact(_line(boxes, *header.size))
        night = re.fullmatch(r"第([1-9][0-9]?)晚", line)
        if night:
            return PhaseReading(int(night[1]), "night")
        day = _read_day(header, boxes, line)
    with _crop(image, (200, 1510, 1240, 1615)) as banner:
        phase = parse_banner(_line(recognize_text(banner), *banner.size))
    return PhaseReading(day, phase)
