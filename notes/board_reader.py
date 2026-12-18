"""从 MuMu 竖屏全图读取右上角的 12 人板名，只处理当前帧。"""

from math import isclose

from PIL import Image

from notes.local_ocr import TextBox, recognize_text

_SUPPORTED = {"镜隐迷踪", "奇迹商人"}
# 只凭完整名称确认其他板子，避免把错字、半截名称或公告当作换板证据。
_OTHER = {
    "狼王魔术师", "狼王摄梦人", "狼王守卫", "白狼王守卫", "狼美人骑士",
    "预女猎白", "预女猎守", "机械通灵", "石像守墓",
}
_SPACING = str.maketrans("１２", "12", " \t\u3000\u00a0")


def _parse(boxes: tuple[TextBox, ...]) -> str | None:
    if not boxes:
        return None
    row = sorted(boxes, key=lambda box: box.left)
    if (any(box.confidence < .6 or box.bottom - box.top < 20 for box in row)
            or abs(row[0].left + row[-1].right - 350) > 140
            or any(abs(box.top + box.bottom - 76) > 40 for box in row)
            or max(box.top for box in row) >= min(box.bottom for box in row)
            or any(not -12 <= b.left - a.right <= 40 for a, b in zip(row, row[1:]))):
        return None

    label = "".join(box.text for box in row).translate(_SPACING)
    if not label.startswith("12人"):
        return None
    name = label[3:]
    if name in _SUPPORTED:
        return name
    return "unsupported" if name in _OTHER else None


def read_board(image: Image.Image) -> str | None:
    """返回支持的板名、已知其他板子的 unsupported，或证据不足时的 None。"""
    if (not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1
            or not isclose(image.width / image.height, 1440 / 2560, rel_tol=.01)):
        return None

    # 先裁再缩放，滤波不引入板名区域以外的内容。
    w, h = image.size
    area = (round(920 * w / 1440), round(104 * h / 2560),
            round(1270 * w / 1440), round(180 * h / 2560))
    try:
        with image.crop(area) as crop, crop.resize((350, 76), Image.Resampling.LANCZOS) as title:
            return _parse(recognize_text(title))
    except (ValueError, OSError):
        return None
