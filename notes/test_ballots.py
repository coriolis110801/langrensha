"""内存合成票型和公告，OCR 测试替身仅提供文字框与圆圈里的数字。"""

import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from notes.ballots import Ballot, read_ballots
from notes.local_ocr import TextBox
from notes.seat_shapes import SHAPES


def _box(text, x, y):
    return TextBox(text, x - 50, y - 16, x + 50, y + 16, .8)


def _label(image, seat, x, y):
    glyph = Image.fromarray(np.uint8(SHAPES[seat - 1] * 255)).resize((60, 44))
    image.paste(glyph.point(lambda p: 255 if p > 110 else 0), (x - 30, y - 22))


def _overview(selected=600, second=(7, (1, 3, 5, 8, 9, 10))):
    image = Image.new("RGB", (1440, 2560), (165, 117, 115))
    image.paste("white", (selected - 120, 799, selected + 120, 801))
    for top, (target, voters) in [(939, (10, (2, 4, 6, 7, 11, 12))), (1333, second)]:
        rows = len(voters) > 4
        bottom = top + (381 if rows else 251)
        image.paste((181, 144, 140), (190, top, 1248, bottom))
        if target:
            _label(image, target, 306, (top + bottom) // 2 + 75)
        for i, seat in enumerate(voters):
            _label(image, seat, (649, 813, 977, 1142)[i % 4],
                   top + (162 + 162 * (i // 4) if rows else 179))
    return image


def _notice(first=920, rows=((11, 3, 4),), color=(74, 170, 58)):
    image = Image.new("RGB", (1440, 2560), "#37121d")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    for index, row in enumerate(rows):
        y = first + 106 * index
        draw.rectangle((554, y - 3, 602, y + 3), color)
        for x, n in zip((447, 685, 788, 892, 996), row):
            draw.ellipse((x - 39, y - 39, x + 39, y + 39), (247, 235, 197))
            draw.text((x, y), str(n), font=font, anchor="mm", fill=(49, 32, 25))
    return image


_TABS = (_box("警长竞选", 140, 86), _box("第1天放逐", 420, 85), _box("第２天放逐", 700, 84))
_RESULT = _box("投票结果：", 300, 196)


@patch("notes.ballots.recognize_text")
class OverviewTests(unittest.TestCase):
    def test_selected_tab_and_all_seats(self, ocr):
        ocr.return_value = (*_TABS, _RESULT, _box("【10】票数最多！", 600, 196))
        votes = tuple((v, 10 if v in (2, 4, 6, 7, 11, 12) else 7) for v in range(1, 13))
        for x, kind, day in ((320, "sheriff_vote", 1), (600, "exile_vote", 1),
                             (880, "exile_vote", 2)):
            with self.subTest(x=x):
                self.assertEqual(read_ballots(_overview(x)),
                                 (Ballot(kind, day, 1, votes, "overview", False),))

    def test_explicit_abstention_tie_and_revote(self, ocr):
        ocr.return_value = (*_TABS, _RESULT, _box("第２轮平票", 600, 196), _box("弃票", 130, 770))
        image = _overview(second=(None, (3, 9)))
        result, = read_ballots(image)
        self.assertTrue(result.tied)
        self.assertEqual(result.round, 2)
        self.assertIn((3, 0), result.votes)
        self.assertIn((9, 0), result.votes)
        ocr.return_value = (*_TABS, _RESULT, _box("重新投票", 620, 196))
        result, = read_ballots(image)
        self.assertIsNone(result.round)
        self.assertEqual(len(result.votes), 6)

    def test_repeated_vote_and_conflict(self, ocr):
        ocr.return_value = (*_TABS, _RESULT)
        self.assertEqual(len(read_ballots(_overview(second=(10, (2,))))[0].votes), 6)
        self.assertEqual(read_ballots(_overview(second=(7, (2,)))), ())

    def test_ambiguous_selection_missing_label_or_results(self, ocr):
        image = _overview()
        for boxes in (_TABS, (_RESULT,), (*_TABS, _RESULT, _box("第3天放逐", 420, 86))):
            ocr.return_value = boxes
            self.assertEqual(read_ballots(image), ())
        ocr.return_value = (*_TABS, _RESULT)
        image.paste("white", (200, 799, 440, 801))
        self.assertEqual(read_ballots(image), ())

    def test_wrong_format_and_empty_page(self, ocr):
        with self.assertRaises(ValueError):
            read_ballots(Image.new("L", (720, 1280)))
        for size in ((1280, 720), (720, 1280), (1440, 2560)):
            self.assertEqual(read_ballots(Image.new("RGB", size)), ())
        ocr.assert_not_called()


@patch("notes.ballots.recognize_text")
@patch("notes.ballots.recognize_digits")
class NoticeTests(unittest.TestCase):
    def test_sheriff(self, digits, ocr):
        ocr.return_value = (_box("上警投票：【11号】票数最多！", 315, 140),
                            _box("查看详情", 650, 140), _box("当选", 154, 215))
        digits.side_effect = [11, 3, 4]
        self.assertEqual(read_ballots(_notice().resize((1080, 1920))),
                         (Ballot("sheriff_vote", 1, 1, ((3, 11), (4, 11)), "announcement", False),))

    def test_cropped_header_and_multiple_targets(self, digits, ocr):
        ocr.return_value = (_box("放逐", 153, 72), _box("第3天", 450, 540))
        digits.side_effect = [12, 1, 4, 6, 9, 4, 5, 6, 12]
        image = _notice(776, ((12, 1, 4, 6, 9), (4, 5), (6, 12)), (230, 113, 41))
        image.paste("#d0a382", (645, 1003, 725, 1007))
        self.assertEqual(read_ballots(image), (Ballot(
            "exile_vote", None, 1, ((1, 12), (4, 12), (5, 4), (6, 12), (9, 12), (12, 6)),
            "announcement", False),))

    def test_explicit_day_and_conflicting_winner(self, digits, ocr):
        ocr.return_value = (_box("第２天放逐投票：【11号】票数最多！", 315, 140),
                            _box("查看详情", 650, 140), _box("放逐", 154, 215))
        digits.side_effect = [11, 3, 4, 7]
        self.assertEqual(read_ballots(_notice())[0].day, 2)
        self.assertEqual(read_ballots(_notice()), ())

    def test_wrong_arrow_missing_identity_or_invalid_digits(self, digits, ocr):
        ocr.return_value = (_box("放逐", 153, 216),)
        self.assertEqual(read_ballots(_notice(color="black")), ())
        ocr.return_value = (_box("【11号】被放逐！", 210, 216),)
        self.assertEqual(read_ballots(_notice()), ())
        digits.assert_not_called()
        ocr.return_value = (_box("放逐", 153, 216),)
        digits.side_effect = [11, None, 13]
        self.assertEqual(read_ballots(_notice()), ())
