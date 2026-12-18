"""合成竖屏和文字框，不连接 MuMu 或本机 OCR。"""

import unittest
from unittest.mock import patch

from PIL import Image

from notes.board_reader import read_board
from notes.local_ocr import TextBox


def _box(text, left=30, right=320, top=18, bottom=58, confidence=.95):
    return TextBox(text, left, top, right, bottom, confidence)


@patch("notes.board_reader.recognize_text")
class BoardReaderTests(unittest.TestCase):
    def setUp(self):
        self.frame = self.enterContext(Image.new("RGB", (450, 800), "red"))
        self.frame.paste("navy", (288, 32, 397, 56))

    def test_title_crop_and_complete_names(self, ocr):
        for label, expected in [
            ("12人镜隐迷踪", "镜隐迷踪"), ("１ ２人　奇迹 商人", "奇迹商人"),
            ("12人狼王魔术师", "unsupported"), ("12人狼王摄梦人", "unsupported"),
        ]:
            with self.subTest(label=label):
                ocr.return_value = (_box(label),)
                self.assertEqual(read_board(self.frame), expected)
        title = ocr.call_args.args[0]
        self.assertEqual(title.size, (350, 76))

    def test_scaled_crop_contains_only_title_pixels(self, ocr):
        def recognize(title):
            self.assertEqual(title.getextrema(), ((0, 0), (0, 0), (128, 128)))
            return (_box("踪", 282, 322), _box("12人", 30, 118),
                    _box("迷", 235, 280), _box("镜隐", 124, 230))
        ocr.side_effect = recognize
        self.assertEqual(read_board(self.frame), "镜隐迷踪")
        ocr.assert_called_once()

    def test_ambiguous_text_is_not_evidence_of_another_board(self, ocr):
        for label in ("奇迹商人", "9人奇迹商人", "12人", "12人奇迹商", "12人镜隐迷综",
                      "12人狼王魔术", "12人投票结束", "公告12人奇迹商人", "12人奇迹商人发言",
                      "12人\n奇迹商人", "⑫人镜隐迷踪", "12人镜隐迷踪12人奇迹商人"):
            with self.subTest(label=label):
                ocr.return_value = (_box(label),)
                self.assertIsNone(read_board(self.frame))

    def test_reject_multiline_conflicting_small_or_uncertain_boxes(self, ocr):
        for boxes in [
            (), (_box("12人奇迹商人", confidence=.2),),
            (_box("12人", 30, 120, confidence=.3), _box("镜隐迷踪", 125, 310)),
            (_box("12人", 30, 120, 8, 32), _box("镜隐迷踪", 125, 310, 40, 64)),
            (_box("12人", 30, 180), _box("镜隐迷踪", 125, 310)),
            (_box("12人", 30, 100), _box("镜隐迷踪", 200, 310)),
            (_box("12人狼王魔术师", top=31, bottom=45),),
            (_box("12人奇迹商人"), _box("12人镜隐迷踪")),
        ]:
            with self.subTest(boxes=boxes):
                ocr.return_value = boxes
                self.assertIsNone(read_board(self.frame))

    def test_missing_frame_unsupported_geometry_and_ocr_failure(self, ocr):
        for image in (None, Image.new("RGB", (800, 450)), Image.new("L", (450, 800))):
            self.assertIsNone(read_board(image))
        ocr.assert_not_called()
        ocr.side_effect = [(_box("12人奇迹商人"),), ValueError("识别失败")]
        self.assertEqual(read_board(self.frame), "奇迹商人")
        self.assertIsNone(read_board(self.frame))
