"""合成发言标签和模拟时钟、OCR。只验证逐帧选座，不测浏览器响应时间。"""

import unittest
from unittest.mock import patch

from notes.number import NumberDetector
from notes.test_number import _frame


class ShortTurnTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("notes.number._tesseract", return_value="mock"))
        self.clock = self.enterContext(patch("notes.number.monotonic"))
        self.ocr = self.enterContext(patch("notes.number._recognize"))

    def replay(self, times_ms, readings, expected, *, reused=0):
        detector = NumberDetector()
        self.ocr.reset_mock()
        for ms, digit, seat in zip(times_ms, readings, expected, strict=True):
            printed = 8 if digit is None else digit
            with self.subTest(ms=ms, digit=digit), _frame(str(printed)) as image:
                self.clock.return_value = ms / 1000
                if digit is None:  # 留下「【8号】发言」，去掉「中」
                    image.paste("black", (730, 1536, 773, 1586))
                self.ocr.return_value = printed
                self.assertEqual(detector.update(image), (seat, None))
        self.assertEqual(self.ocr.call_count, len(readings) - readings.count(None) - reused)

    def test_one_then_two_seconds(self):
        # 首次取样固定在 200 ms，分别按两版实测中位间隔重放同一段发言。
        for interval, expected in ((957, [None, None, 3]),
                                   (276, [None, 8, 8, None] + [3] * 7)):
            with self.subTest(interval=interval):
                times = range(200, 3000, interval)
                # 276ms 间隔下，8 号命中一次，3 号命中五次。
                self.replay(times, [8 if t < 1000 else 3 for t in times], expected,
                            reused=6 if interval == 276 else 0)

    def test_incomplete_label_breaks_confirmation(self):
        self.replay(range(0, 1500, 250), [8, 8, None, None, 8, 8],
                    [None, 8, None, None, None, 8])

    def test_single_wrong_number_clears_previous_seat(self):
        self.replay(range(0, 1250, 250), [8, 8, 3, 8, 8],
                    [None, 8, None, None, 8])

    def test_alternating_numbers_never_confirm(self):
        self.replay(range(0, 2000, 250), [3, 8] * 4, [None] * 8)

    def test_stale_first_reading_cannot_confirm(self):
        self.replay([0, 1501, 1751], [8, 8, 8], [None, None, 8])
