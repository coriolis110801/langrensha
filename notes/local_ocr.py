"""本机 Vision OCR。只通过内存管道交换裁片和文字框。"""

from dataclasses import dataclass
from io import BytesIO
import json
from pathlib import Path
import subprocess

from PIL import Image

_HELPER = Path(__file__).resolve().parents[1] / "ocr" / "build" / "vision-ocr"


@dataclass(frozen=True)
class TextBox:
    """输入图左上原点的像素坐标。右、下边界不含在框内。"""

    text: str
    left: int
    top: int
    right: int
    bottom: int
    confidence: float


def _decode(item, width, height):
    box = TextBox(**item)
    if not (isinstance(box.text, str) and box.text.strip()
            and all(type(v) is int for v in (box.left, box.top, box.right, box.bottom))
            and 0 <= box.left < box.right <= width and 0 <= box.top < box.bottom <= height
            and type(box.confidence) in (float, int) and 0 <= box.confidence <= 1):
        raise ValueError
    return box


def recognize_text(image: Image.Image) -> tuple[TextBox, ...]:
    """读取一张内存 RGB 图。未读到文字返回空元组，工具异常抛 ValueError。"""
    if not isinstance(image, Image.Image) or image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("请提供有效的 RGB 裁片")
    with BytesIO() as buf:
        try:
            image.save(buf, "PNG")
            data = subprocess.run(
                [str(_HELPER)], input=buf.getvalue(), stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=5, check=True,
            ).stdout
        except FileNotFoundError:
            raise ValueError("未找到本机文字识别工具，请先运行 ./ocr/build.sh") from None
        except subprocess.TimeoutExpired:
            raise ValueError("本机文字识别超时，请重试") from None
        except (ValueError, OSError, subprocess.CalledProcessError):
            raise ValueError("本机文字识别失败，请检查裁片和 Vision 工具") from None
    try:
        items = json.loads(data)
        if not isinstance(items, list):
            raise ValueError
        return tuple(_decode(item, *image.size) for item in items)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("本机文字识别结果格式错误") from None
