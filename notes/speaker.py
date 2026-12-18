"""在内存中按标志位置识别发言座位。"""

from math import ceil, floor, isclose

import numpy as np
from PIL import Image

# 标志缩放到 16 像素，周围各留 2 像素背景，再各搜索 6 像素的偏移。
_ICON, _TILE, _SHIFT = 16, 20, 6
_HIT, _AMBIGUOUS = 0.82, 0.72


def _check_image(image):
    if not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("请提供有效的 RGB 画面")
    try:
        image.load()
    except (ValueError, OSError):
        raise ValueError("无法读取画面，请重试") from None


def _region(image, point, size):
    width = _TILE + 2 * _SHIFT
    half = size * image.width * width / (2 * _ICON)
    x, y = point[0] * image.width + 0.5, point[1] * image.height + 0.5
    left, top, right, bottom = floor(x - half), floor(y - half), ceil(x + half), ceil(y + half)
    crop = image.crop((max(left, 0), max(top, 0), min(right, image.width), min(bottom, image.height)))
    if crop.size != (right - left, bottom - top):
        # 靠边时复制边缘，避免黑色补边在空白画面中形成假标志。
        pad = ((max(-top, 0), max(bottom - image.height, 0)),
               (max(-left, 0), max(right - image.width, 0)), (0, 0))
        crop = Image.fromarray(np.pad(np.asarray(crop), pad, mode="edge"))
    box = (x - half - left, y - half - top, x + half - left, y + half - top)
    resized = crop.resize((width, width), Image.Resampling.BILINEAR, box)
    return np.asarray(resized, dtype=np.float32)


class Detector:
    def __init__(self, image: Image.Image, points: list, active: int, size: float):
        _check_image(image)
        if not isinstance(points, (tuple, list)) or not 2 <= len(points) <= 12:
            raise ValueError("请按座号标出 2 到 12 个发言标志中心")
        if type(active) is not int or not 1 <= active <= len(points):
            raise ValueError("当前发言座号无效")
        if type(size) not in (int, float) or not 0.015 <= size <= 0.10 or size * image.width < 2:
            raise ValueError("标志边长应为图宽的 1.5% 到 10%，且至少为 2 像素")
        for point in points:
            if (not isinstance(point, (tuple, list)) or len(point) != 2
                    or not all(type(v) in (int, float) and 0 < v < 1 for v in point)):
                raise ValueError("请在画面内标出每个座位的标志中心")
        self._points = tuple(tuple(p) for p in points)
        if len({(round(x * image.width), round(y * image.height)) for x, y in points}) != len(points):
            raise ValueError("各座位的标志中心不能重合")

        self._size = size
        self._aspect = image.width / image.height
        region = _region(image, points[active - 1], size)
        tile = region[_SHIFT:-_SHIFT, _SHIFT:-_SHIFT]
        self._template = tile - tile.mean(axis=(0, 1))
        self._energy = float(np.sum(self._template ** 2))
        if self._energy < self._template.size * 12 ** 2:
            raise ValueError("发言标志对比度过低，请对准亮起的标志重新校准")
        if self._match(image)[0] != active:
            raise ValueError("发言标志不唯一，请等到仅一个座位亮起再校准")
        self._previous = None

    def _score(self, region):
        windows = np.lib.stride_tricks.sliding_window_view(region, (_TILE, _TILE), axis=(0, 1))
        centered = windows - windows.mean(axis=(-2, -1), keepdims=True)
        # 按通道去均值，保留颜色和对比度差异，避免把灰暗的同形图标当成亮起。
        energy = np.einsum("...chw,...chw->...", centered, centered)
        dot = np.einsum("...chw,hwc->...", centered, self._template)
        mirror = np.einsum("...chw,hwc->...", centered, self._template[:, ::-1])
        scores = 2 * np.maximum(dot, mirror) / (self._energy + energy)
        return float(np.clip(scores.max(), 0, 1))

    def _match(self, image):
        scores = [self._score(_region(image, point, self._size)) for point in self._points]
        first, second = sorted(scores, reverse=True)[:2]
        if first < _HIT or second >= _AMBIGUOUS:
            return None, first
        return scores.index(first) + 1, first

    def update(self, image: Image.Image) -> tuple[int | None, float]:
        """返回连续两帧唯一命中的座号，以及本帧最高相似度。"""
        previous, self._previous = self._previous, None
        _check_image(image)
        if (not isclose(image.width / image.height, self._aspect, rel_tol=0.01)
                or image.width * self._size < 2):
            return None, 0.0
        seat, score = self._match(image)
        self._previous = seat
        return (seat if seat == previous else None), score
