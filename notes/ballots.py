"""从内存中的票型一览和房间公告读取本帧可核对的投票。"""

from dataclasses import dataclass
from math import isclose
import re
from unicodedata import normalize

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from notes.local_ocr import recognize_text
from notes.number import recognize_digits
from notes.seat_shapes import SHAPES


@dataclass(frozen=True)
class Ballot:
    kind: str
    day: int | None
    round: int | None
    votes: tuple[tuple[int, int], ...]
    source: str
    tied: bool


_ENERGY = np.square(SHAPES).sum((1, 2))
_COLUMNS = (649, 813, 977, 1142)


def _runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def _card_spans(rgb):
    # 卡片右边的空白带，排除头像、票数和分隔行。
    band = rgb[906:2036, 1214:1227].astype(np.int16)
    ink = (np.abs(band - (181, 144, 140)) <= (10, 13, 13)).all(2)
    return [(int(a + 906), int(b + 906)) for a, b in _runs(ink.mean(1) > .55)
            if b - a >= 230]


def _strokes(tile):
    # 只取穿过中线的独立白字。头像和装饰也会有亮色，排除触边及大小不符的连通块。
    white = tile.mean(2) > 175
    labels = Image.fromarray(white.astype(np.uint8)).copy()
    for index, x in enumerate(np.flatnonzero(white[44]), 2):
        if labels.getpixel((int(x), 44)) == 1:
            ImageDraw.floodfill(labels, (int(x), 44), index)
    areas = np.asarray(labels)
    ink = np.zeros_like(white)
    for label in np.unique(areas[44]):
        if label < 2:
            continue
        ys, xs = np.nonzero(areas == label)
        if (0 < xs.min() and xs.max() < 95 and 0 < ys.min() and ys.max() < 87
                and 27 <= np.ptp(ys) <= 56 and 4 <= np.ptp(xs) <= 37):
            ink[ys, xs] = True
    if ink.sum() < 115:
        return None
    mask = Image.fromarray(ink.astype(np.uint8) * 255)
    rim = (np.asarray(mask.filter(ImageFilter.MaxFilter(5))) > 0) & ~ink
    if (tile[rim].mean(1) < 135).mean() < .4:
        return None
    return mask


def _seat_scores(rgb, x, y):
    """按整组数字的覆盖度匹配，避免把 11 拆成两个 1。"""
    mask = _strokes(rgb[y - 44:y + 44, x - 48:x + 48])
    scores = np.zeros(12)
    if mask is None:
        return scores
    for width in (48, 44, 40, 36):
        scaled = mask.resize((width, round(width * 88 / 96)), Image.Resampling.BOX)
        windows = np.lib.stride_tricks.sliding_window_view(
            np.asarray(scaled, dtype=np.float32) / 255, (22, 30))
        # 一格约 2 像素。只允许少量水平偏移，避免 11 的半边命中 1。
        center = (width - 30) // 2
        windows = windows[:, center - 3:center + 4]
        overlap = np.einsum("...ij,kij->...k", windows, SHAPES)
        energy = np.square(windows).sum((-2, -1))[..., None]
        similarity = 2 * overlap / (energy + _ENERGY)
        scores = np.maximum(scores, similarity.max((0, 1)))
    return scores


def _seat(rgb, x, y):
    scores = _seat_scores(rgb, x, y)
    second, best = scores.argsort()[-2:]
    if scores[best] >= .69 and scores[best] - scores[second] >= .055:
        return int(best + 1)
    return None


def _clean(text):
    return "".join(normalize("NFKC", text).split())


def _selection(rgb):
    # 只认一条白色下划线，不能按标签出现顺序猜当前页。
    white = (rgb[796:804, 180:1250].min(2) >= 202).any(0)
    lines = [180 + int(a + b) // 2 for a, b in _runs(white) if 210 <= b - a <= 267]
    return lines[0] if len(lines) == 1 else None


def _kind(label):
    if label in ("警长竞选", "上警投票", "警长投票"):
        return "sheriff_vote", 1
    match = re.fullmatch(r"(?:第([1-9][0-9]?)天)?放逐(?:投票)?", label)
    if match:
        return "exile_vote", int(match[1]) if match[1] else None
    return None


def _round(label):
    rounds = set(re.findall(r"第([1-9][0-9]?|一|二|三)轮", label))
    if len(rounds) == 1:
        value = rounds.pop()
        return int(value) if value.isdigit() else "一二三".index(value) + 1
    if not rounds and not re.search("轮|重投|再次|重新|PK", label, re.I):
        return 1
    return None


def _result(identity, info, pairs, source):
    # 同一投票人重复出现时，仅接受完全一致的记录。
    votes = {}
    for voter, target in pairs:
        if not 1 <= voter <= 12 or not 0 <= target <= 12:
            return ()
        if voter in votes and votes[voter] != target:
            return ()
        votes[voter] = target
    if not votes:
        return ()
    return (Ballot(*identity, _round(info), tuple(sorted(votes.items())), source, "平票" in info),)


def _overview(image, rgb, selected):
    with image.crop((180, 680, 1250, 1820)) as crop:
        boxes = recognize_text(crop)
    lines = [(180 + (b.left + b.right) // 2, 680 + (b.top + b.bottom) // 2,
              _clean(b.text)) for b in sorted(boxes, key=lambda b: b.left)]
    label = "".join(text for x, y, text in lines if 733 <= y < 796 and abs(x - selected) <= 126)
    identity = _kind(label)
    info = "".join(text for _, y, text in lines if 807 <= y < 939)
    if not identity or "投票结果" not in info:
        return ()
    pairs = []
    for top, bottom in _card_spans(rgb):
        # 不从截断卡片反推中心，换行后右侧数字的行距为 162。
        height = bottom - top
        if abs(height - 251) <= 12:
            offsets = (179,)
        elif abs(height - 381) <= 12:
            offsets = (162, 324)
        elif abs(height - 543) <= 12:
            offsets = (162, 324, 486)
        else:
            continue
        target = _seat(rgb, 306, (top + bottom) // 2 + 75)
        abstain = any(text == "弃票" and x < 422 and top < y < bottom for x, y, text in lines)
        if abstain and target is not None:
            return ()
        if abstain:
            target = 0
        if target is None:
            continue
        for dy in offsets:
            for x in _COLUMNS:
                voter = _seat(rgb, x, top + dy)
                if voter is not None:
                    pairs.append((voter, target))
    return _result(identity, info, pairs, "overview")


def _cream(rgb):
    return (np.abs(rgb.astype(np.int16) - (247, 235, 197)) <= (24, 25, 28)).all(-1)


def _notice_rows(rgb):
    # 以投票人首列的浅色圆定位，再核对同一行的橙色或绿色箭头。
    strip = _cream(rgb[640:1430, 647:723])
    arrows = rgb[640:1430, 536:623].astype(np.int16)
    orange = (np.abs(arrows - (230, 113, 41)) <= (33, 35, 31)).all(2)
    green = (np.abs(arrows - (74, 170, 58)) <= (33, 35, 31)).all(2)
    intact = strip.sum(1) >= 24
    for a, b in _runs(~intact):
        if b - a <= 6:
            intact[a:b] = True
    rows = []
    for a, b in _runs(intact):
        if 61 <= b - a <= 84:
            y = int(a + b) // 2
            if (orange | green)[y - 20:y + 21].sum() >= 80:
                rows.append(y + 640)
    return rows


_RADIUS2 = np.square(np.arange(-36, 37))
_RING = (_RADIUS2[:, None] + _RADIUS2[None, :] >= 30 ** 2) & (
    _RADIUS2[:, None] + _RADIUS2[None, :] <= 35 ** 2)


def _circle(rgb, x, y):
    tile = rgb[y - 36:y + 37, x - 36:x + 37]
    if _cream(tile[_RING]).mean() < .75:
        return None
    digits = tile[10:63, 9:64].max(2) < 149
    spans = _runs(digits.sum(0) >= 2)
    if len(spans) not in (1, 2):
        return None
    for left, right in spans:
        if not 4 <= right - left <= 28 or digits[:, left:right].any(1).sum() < 22:
            return None
    if abs(spans[0, 0] + spans[-1, 1] - digits.shape[1]) > 10:
        return None
    value = recognize_digits(digits, len(spans))
    return value if value is not None and 1 <= value <= 12 else None


def _announcement(image, rgb):
    rows = _notice_rows(rgb)
    if not rows:
        return ()
    with image.crop((300, 640, 1135, 1430)) as crop:
        boxes = recognize_text(crop)
    lines = [(300 + (b.left + b.right) // 2, 640 + (b.top + b.bottom) // 2,
              _clean(b.text)) for b in sorted(boxes, key=lambda b: b.left)]
    first = rows[0]
    actions = {text for x, y, text in lines if text in ("当选", "放逐")
               and abs(x - 447) < 64 and abs(y + 64 - first) < 18}
    header = "".join(text for x, y, text in lines if abs(y + 140 - first) < 22)
    match = re.fullmatch(r"((?:第[1-9][0-9]?天)?放逐投票|上警投票|警长投票)"
                         r":(.+)(?:查看详情)", header)
    identity = _kind(match[1]) if match else None
    if len(actions) > 1:
        return ()
    if actions:
        action = _kind("警长投票" if "当选" in actions else "放逐")
        if identity and action[0] != identity[0]:
            return ()
        identity = identity or action
    if not identity:
        return ()
    winner = re.search(r"【([1-9]|1[0-2])号?】票数最多", header) if match else None
    pairs = []
    for i, y in enumerate(rows):
        if i and abs(y - rows[i - 1] - 106) > 9:
            break
        target = _circle(rgb, 447, y)
        if any(text == "弃票" and abs(x - 447) < 60 and abs(cy - y) < 36
               for x, cy, text in lines):
            if target is not None:
                return ()
            target = 0
        if i == 0 and actions and winner and target != int(winner[1]):
            return ()
        if target is None:
            continue
        for x in (685, 788, 892, 996):
            voter = _circle(rgb, x, y)
            if voter is not None:
                pairs.append((voter, target))
    return _result(identity, header, pairs, "announcement")


def read_ballots(image: Image.Image) -> tuple[Ballot, ...]:
    """读取同一帧内有明确归属的票。无有效结果返回空元组。"""
    if not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("请提供有效的 RGB 画面")
    if not isclose(image.width / image.height, 1440 / 2560, rel_tol=.01):
        return ()
    if image.size != (1440, 2560):
        with image.resize((1440, 2560), Image.Resampling.LANCZOS) as scaled:
            return read_ballots(scaled)
    rgb = np.asarray(image)
    selected = _selection(rgb)
    if selected is not None:
        return _overview(image, rgb, selected)
    return _announcement(image, rgb)
