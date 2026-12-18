"""只用内存合成画面验证阶段、号码双帧确认与本地 OCR。"""

from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from notes import local_ocr, phases
from notes.local_ocr import TextBox, recognize_text
from notes.number import NumberDetector
from notes.phases import PhaseReading, parse_banner, parse_day, read_phase
from notes.test_number import _frame


class LabelTests(unittest.TestCase):
    @patch("notes.number._tesseract", return_value="mock")
    @patch("notes.number._recognize", return_value=8)
    @patch("notes.phases.recognize_text", side_effect=AssertionError)
    def test_matching_seat_and_kind_required_without_extra_ocr(self, vision, digits, exe):
        detector = NumberDetector()
        self.assertIsNone(detector.confirmed_kind)
        for opts, kind in [({}, "day"), ({"election": True}, "election"),
                           ({"elimination": True}, "last_words"), ({}, "day")]:
            with self.subTest(kind=kind), _frame(**opts) as frame:
                self.assertEqual(detector.update(frame), (None, None))
                self.assertIsNone(detector.confirmed_kind)
                detector = deepcopy(detector)
                self.assertEqual(detector.update(frame), (8, None))
                self.assertEqual(detector.confirmed_kind, kind)
        self.assertEqual(digits.call_count, 8)
        vision.assert_not_called()

    @patch("notes.number._tesseract", return_value="mock")
    @patch("notes.number.monotonic", side_effect=[0, 1.5, 3.01, 3.3, 3.5, 3.6, 3.7, 3.8])
    @patch("notes.number._read_label")
    def test_clear_on_exception_blank_and_gap(self, read, clock, exe):
        label = (8, "election")
        read.side_effect = [label, label, label, label, ValueError, label, label, None]
        detector = NumberDetector()
        for expected in [None, 8, None, 8, ValueError, None, 8, None]:
            if expected is ValueError:
                with self.assertRaises(ValueError):
                    detector.update(None)
            else:
                self.assertEqual(detector.update(None), (expected, None))
            self.assertEqual(detector.confirmed_kind, "election" if expected == 8 else None)


class PhaseTests(unittest.TestCase):
    def test_current_banner_only(self):
        for text, phase in [
            ("警长投票", "sheriff_vote"), ("投票选警长中…３０秒", "sheriff_vote"),
            ("放逐投票中⋯23秒", "exile_vote"), ("投票放逐...5秒", "exile_vote"),
            ("投 票 中", "voting"), ("投票中1秒", "voting"),
            ("等待行动中", "waiting"), ("天黑请闭眼", "night"), ("夜间", "night"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse_banner(text), phase)
        for text in ("", "投票", "投票中中", "15秒", "12", "02:34", "天黑请闭眼后",
                     "警长投票已结束", "第3天投票放逐", "3号投票给5号", "选举警长",
                     "放逐投票结果", "昨日警长投票中", "投票中\n5秒", "等待行动中7秒前"):
            with self.subTest(text=text):
                self.assertIsNone(parse_banner(text))

    def test_day_requires_full_label(self):
        self.assertEqual(parse_day("第 ３ 天"), 3)
        self.assertEqual(parse_day("第12天"), 12)
        for text in ("3", "第３", "第0天", "第03天", "第3天3秒", "12秒", "说明第3天"):
            self.assertIsNone(parse_day(text))

    @patch("notes.phases.recognize_text")
    def test_only_scaled_current_regions_and_same_line(self, ocr):
        # 两个允许区域外全为亮红，检查缩放时不会混入历史区的像素。
        def fake(region):
            self.assertEqual(region.getextrema()[0], (0, 0))
            if region.size == (275, 207):
                return (TextBox("天", 198, 110, 248, 160, 1),
                        TextBox("第", 30, 110, 78, 160, 1),
                        TextBox("3", 100, 55, 171, 164, 1))
            self.assertEqual(region.size, (1040, 105))
            return (TextBox("警长投票中", 320, 26, 564, 80, 1),
                    TextBox("…7秒", 568, 34, 680, 77, .7))
        ocr.side_effect = fake
        image = Image.new("RGB", (720, 1280), "red")
        image.paste("black", (290, 0, 428, 104))
        image.paste("black", (100, 755, 620, 808))
        self.assertEqual(read_phase(image), PhaseReading(3, "sheriff_vote"))
        self.assertEqual(ocr.call_count, 2)

    @patch("notes.phases.recognize_digits", side_effect=AssertionError)
    @patch("notes.phases.recognize_text")
    def test_reject_outside_row_multiline_small_type_and_bad_geometry(self, ocr, digits):
        image = Image.new("RGB", (1440, 2560))
        for boxes in [
            (TextBox("投票中", 0, 30, 130, 78, 1),),
            (TextBox("投票中", 443, 40, 597, 60, 1),),
            (TextBox("投票中", 443, 15, 597, 50, 1), TextBox("7秒", 450, 55, 510, 85, 1)),
            (TextBox("历史消息", 318, 30, 490, 80, 1), TextBox("投票中", 490, 30, 644, 80, 1)),
        ]:
            ocr.side_effect = [(TextBox("3", 101, 60, 171, 160, 1),), boxes]
            self.assertEqual(read_phase(image), PhaseReading(None, None))
        ocr.reset_mock()
        self.assertEqual(read_phase(Image.new("RGB", (2560, 1440))), PhaseReading(None, None))
        with self.assertRaises(ValueError):
            read_phase(image.convert("L"))
        ocr.assert_not_called()
        digits.assert_not_called()

    @patch("notes.phases.recognize_digits", return_value=3)
    @patch("notes.phases.recognize_text")
    def test_day_fallback_needs_large_centered_gold_digits_and_no_conflicts(self, ocr, digits):
        image = Image.new("RGB", (1440, 2560), "#48211e")
        draw = ImageDraw.Draw(image)
        draw.rectangle((583, 4, 849, 202), outline="#faca24", width=5)
        draw.line([(692, 57), (740, 57), (740, 104), (697, 104),
                   (740, 104), (740, 160), (690, 160)], fill="#faa400", width=9)
        for header, expected in [
            ((), 3), ((TextBox("第", 30, 110, 78, 160, 1), TextBox("天", 198, 110, 248, 160, 1)), 3),
            ((TextBox("3", 100, 55, 171, 164, 1),), 3),
            ((TextBox("3秒", 100, 55, 171, 164, 1),), None),
        ]:
            ocr.side_effect = [header, ()]
            self.assertEqual(read_phase(image), PhaseReading(expected, None))
        for box in [(685, 96, 751, 127), (745, 51, 765, 166)]:
            image.paste("black", (659, 34, 778, 185))
            image.paste("gold", box)
            ocr.side_effect = [(), ()]
            self.assertEqual(read_phase(image), PhaseReading(None, None))
        self.assertEqual(digits.call_count, 2)


class OCRTests(unittest.TestCase):
    @patch("notes.local_ocr.subprocess.run")
    def test_only_png_on_stdin_and_boxes_relative_to_input(self, run):
        row = dict(text="第3天", left=3, top=6, right=72, bottom=38, confidence=.5)
        run.return_value.stdout = json.dumps([row]).encode()
        image = Image.new("RGB", (100, 50))
        self.assertEqual(recognize_text(image), (TextBox(**row),))
        self.assertEqual(len(run.call_args.args[0]), 1)
        options = run.call_args.kwargs
        self.assertLessEqual(options["timeout"], 5)
        with Image.open(BytesIO(options["input"]), formats=("PNG",)) as png:
            self.assertEqual(image.size, png.size)
        for invalid in (b"null", b"{}", b"[null]", b"[{}]", b"broken",
                        json.dumps([dict(row, right=101)]).encode(),
                        json.dumps([dict(row, confidence=2)]).encode()):
            run.return_value.stdout = invalid
            with self.assertRaisesRegex(ValueError, "格式"):
                recognize_text(image)
        for error in (FileNotFoundError("private"), subprocess.TimeoutExpired("private", 5),
                      subprocess.CalledProcessError(1, "private")):
            run.side_effect = error
            with self.assertRaises(ValueError) as caught:
                recognize_text(image)
            self.assertNotIn("private", str(caught.exception))

    @unittest.skipUnless(local_ocr._HELPER.is_file()
                         and Path("/System/Library/Fonts/STHeiti Medium.ttc").is_file(),
                         "需先在 macOS 运行 ./ocr/build.sh")
    def test_local_vision_chinese_and_top_left_coordinates(self):
        font = ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc", size=50)
        image = Image.new("RGB", (650, 300), "#182034")
        ImageDraw.Draw(image).text((150, 55), "警长投票中", fill="white", font=font, anchor="mm")
        boxes = recognize_text(image)
        self.assertTrue(any(parse_banner(box.text) == "sheriff_vote" and box.left < 50
                            and box.bottom < 130 for box in boxes), boxes)
