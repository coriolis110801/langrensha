"""用内存合成标签验证发言号码识别。"""

import subprocess
import unittest
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch
import weakref

from PIL import Image, ImageDraw, ImageFont

from notes.number import NumberDetector, _digits, read_number


def _frame(text="8", shift=0, color="white", election=False, elimination=False):
    image = Image.new("RGB", (1440, 2560), "#182034")
    draw = ImageDraw.Draw(image)
    x = 465 - 15 * (len(text) - 1) + shift
    y = 1536
    right = x + 103 + 30 * (len(text) - 1)

    def line(start, *points, width=4):
        draw.line([(start + u, y + v) for u, v in points], color, width)

    line(x, (15, 1), (2, 1), (2, 48), (15, 48), width=5)
    line(right, (0, 1), (13, 1), (13, 48), (0, 48), width=5)
    font = ImageFont.load_default(size=50)
    for i, digit in enumerate(text):
        draw.text((x + 33 + 30 * i, y + 24), digit, fill=color, font=font, anchor="mm")

    # 手画汉字，独立于模块内的特征数据。
    start = right - 51
    line(start, (7, 14), (7, 3), (37, 3), (37, 14), (7, 14))
    line(start, (0, 21), (44, 21), width=3)
    line(start, (12, 22), (9, 29), (35, 29), (33, 43), (29, 46), (19, 46))
    if election:
        # 警
        start = right + 53
        line(start, (0, 4), (24, 4), width=3)
        for dx in (7, 17):
            line(start, (dx, 0), (dx, 7), width=3)
        line(start, (7, 7), (1, 15), width=3)
        line(start, (5, 10), (22, 10), (21, 22), (17, 22), width=3)
        line(start, (6, 14), (15, 14), (15, 20), (6, 20), (6, 14), width=3)
        line(start, (32, 0), (25, 11), width=3)
        line(start, (29, 6), (47, 6), width=3)
        line(start, (42, 6), (36, 16), (26, 22), width=3)
        line(start, (30, 9), (36, 16), (46, 22), width=3)
        line(start, (21, 22), (24, 26), width=3)
        line(start, (1, 26), (46, 26), width=3)
        for dy in (31, 36):
            line(start, (8, dy), (39, dy), width=3)
        line(start, (9, 48), (9, 41), (38, 41), (38, 48))
        line(start, (9, 47), (38, 47), width=3)
        # 上
        start = right + 107
        line(start, (21, 1), (21, 46), width=5)
        line(start, (21, 19), (43, 19), width=5)
        line(start, (0, 46), (46, 46))
    elif elimination:
        # 出
        start = right + 56
        line(start, (21, 1), (21, 44), width=5)
        line(start, (5, 5), (5, 21), (37, 21), (37, 5), width=5)
        line(start, (2, 28), (2, 44), (39, 44), (39, 48), width=5)
        line(start, (39, 28), (39, 44), width=5)
        # 局
        start = right + 106
        line(start, (8, 3), (40, 3), (40, 14), (8, 14))
        line(start, (8, 3), (8, 26), (6, 37), (1, 46))
        line(start, (8, 22), (43, 22), (42, 44), (40, 47), (33, 47))
        line(start, (15, 44), (15, 29), (32, 29), (32, 41), (15, 41))
    if election or elimination:
        right += 106
    start = right + 53
    line(start, (11, 3), (6, 13), (47, 13))
    line(start, (23, 0), (17, 22), (10, 35), (1, 42))
    line(start, (33, 1), (38, 7))
    line(start, (17, 21), (38, 21), (28, 37), (12, 47))
    line(start, (17, 22), (26, 36), (45, 47))
    start = right + 107
    line(start, (20, 1), (25, 7))
    line(start, (0, 11), (46, 11))
    line(start, (7, 19), (39, 19))
    line(start, (7, 27), (39, 27), width=3)
    line(start, (7, 46), (7, 35), (39, 35), (39, 46), (7, 46))
    start = right + 162
    line(start, (2, 33), (2, 11), (40, 11), (40, 33))
    line(start, (0, 29), (42, 29))
    line(start, (21, 0), (21, 48))
    return image


class NumberTests(unittest.TestCase):
    def setUp(self):
        which = patch("notes.number.shutil.which", return_value="/usr/local/bin/tesseract")
        self.which = which.start()
        self.addCleanup(which.stop)
        run = patch("notes.number.subprocess.run")
        self.run = run.start()
        self.addCleanup(run.stop)

    def test_all_seats_translation_and_scale(self):
        for seat in range(1, 13):
            with self.subTest(seat=seat):
                self.run.return_value.stdout = f"{seat}\n".encode()
                self.assertEqual(read_number(_frame(str(seat), -35 + seat * 7)), seat)
        for size in ((720, 1280), (1080, 1920), (2160, 3840)):
            with self.subTest(size=size):
                self.run.return_value.stdout = b"11\n"
                self.assertEqual(read_number(_frame("11").resize(size)), 11)

    def test_only_one_complete_label_is_read(self):
        damaged = [_frame() for _ in range(7)]
        for frame, (x, end) in zip(damaged, [(465, 481), (485, 509), (517, 562),
                                            (568, 584), (621, 669), (675, 722), (730, 773)]):
            # 数字或括号消失，或汉字被宽度正确的白块取代。
            frame.paste("black" if x in (465, 485, 568) else "white", (x, 1536, end, 1586))
        duplicate = _frame(shift=-90)
        duplicate.paste(_frame(shift=265).crop((710, 1536, 1100, 1586)), (710, 1536))
        for image in [*damaged, duplicate, _frame(color=(255, 255, 190)),
                      Image.new("RGB", (720, 1280)), _frame().resize((1080, 2160))]:
            self.assertIsNone(read_number(image))
        self.run.assert_not_called()

    def test_election_requires_two_frames_and_scales(self):
        detector = NumberDetector()
        self.run.return_value.stdout = b"1"
        self.assertEqual(detector.update(_frame("1", -53, election=True)), (None, None))
        self.assertEqual(detector.update(_frame("1", -27, election=True)), (1, None))
        self.run.return_value.stdout = b"11"
        for size in ((720, 1280), (1080, 1920), (2160, 3840)):
            with self.subTest(size=size):
                self.assertEqual(read_number(_frame("11", election=True).resize(size)), 11)

    def test_left_aligned_election_labels(self):
        for seat in (11, 12):
            for left in (333, 250):
                with self.subTest(seat=seat, left=left):
                    self.run.return_value.stdout = str(seat).encode()
                    frame = _frame(str(seat), left - 450, election=True)
                    detector = NumberDetector()
                    self.assertEqual(detector.update(frame), (None, None))
                    self.assertEqual(detector.update(frame), (seat, None))
                    self.assertEqual(detector.confirmed_kind, "election")

    def test_left_noise_and_clipped_election_are_not_labels(self):
        noise = _frame("11", 333 - 450, election=True)
        noise.paste("white", (250, 1536, 349, 1586))
        self.assertIsNone(read_number(noise))
        self.assertIsNone(read_number(_frame("12", 235 - 450, election=True)))
        self.run.assert_not_called()

    def test_election_requires_exact_prefix_and_complete_suffix(self):
        frame = _frame("1", -53, election=True)
        for x, end in [(568, 616), (622, 669), (674, 722), (728, 775), (783, 826)]:
            with self.subTest(x=x):
                damaged = frame.copy()
                damaged.paste("black", (x, 1536, end, 1586))
                self.assertIsNone(read_number(damaged))
        # 将「警」「上」分别换成同宽的「发」「言」，保留后面的完整「发言中」。
        for x, end in [(568, 616), (622, 669)]:
            with self.subTest(replaced=x):
                damaged = frame.copy()
                damaged.paste(frame.crop((x + 106, 1536, end + 106, 1586)), (x, 1536))
                self.assertIsNone(read_number(damaged))
        self.run.assert_not_called()

    def test_elimination_requires_two_frames_and_scales(self):
        detector = NumberDetector()
        self.run.return_value.stdout = b"3"
        self.assertEqual(detector.update(_frame("3", -68, elimination=True)), (None, None))
        self.assertEqual(detector.update(_frame("3", -53, elimination=True)), (3, None))
        self.run.return_value.stdout = b"12"
        for size in ((720, 1280), (1080, 1920), (2160, 3840)):
            with self.subTest(size=size):
                self.assertEqual(read_number(_frame("12", elimination=True).resize(size)), 12)

    def test_elimination_rejects_missing_glyphs_and_mixed_prefixes(self):
        frame = _frame("3", -68, elimination=True)
        for x, end in [(556, 598), (606, 652), (659, 707), (713, 760), (768, 811)]:
            with self.subTest(x=x):
                damaged = frame.copy()
                damaged.paste("black", (x, 1536, end, 1586))
                self.assertIsNone(read_number(damaged))
        # 「警局」「出上」各含两个已知字，不能混拼为合法标签。
        election = _frame("3", -68, election=True)
        for box in ((553, 1536, 601, 1586), (606, 1536, 654, 1586)):
            with self.subTest(box=box):
                mixed = frame.copy()
                mixed.paste(election.crop(box), box)
                self.assertIsNone(read_number(mixed))
        self.run.assert_not_called()

    def test_digit_count_range_and_strict_output(self):
        for printed, bad in [("8", b"0"), ("8", b"11"), ("8", b"8\n8"), ("8", b"?"),
                             ("11", b"1"), ("11", b"01"), ("11", b"13"), ("11", b"")]:
            with self.subTest(printed=printed, bad=bad):
                self.run.return_value.stdout = bad
                self.assertIsNone(read_number(_frame(printed)))
        self.assertEqual(self.run.call_count, 8)

    def test_empty_single_digit_retry_uses_only_in_memory_digit_crop(self):
        self.run.side_effect = [subprocess.CompletedProcess([], 0, data) for data in (b"", b"1\n")]
        with patch.dict("os.environ", PATH="/usr/bin"):
            self.assertEqual(read_number(_frame("1")), 1)
        self.assertIn("/usr/local/bin", self.which.call_args.kwargs["path"].split(":"))
        self.assertEqual(self.run.call_count, 2)
        for mode, call in zip(("7", "8"), self.run.call_args_list):
            argv = call.args[0]
            self.assertEqual(argv[1:3], ["stdin", "stdout"])
            self.assertEqual(argv[argv.index("--psm") + 1], mode)
            self.assertIn("tessedit_char_whitelist=0123456789", argv)
            self.assertTrue(0 < call.kwargs["timeout"] <= 2)
            self.assertTrue(call.kwargs["check"])
            with Image.open(BytesIO(call.kwargs["input"])) as image:
                self.assertEqual(image.size, (36 * 3 + 48, 150 + 48))
                self.assertEqual(image.mode, "L")

    def test_two_equal_frames_copy_and_interruptions(self):
        detector = NumberDetector()
        self.run.return_value.stdout = b"8"
        frame = _frame()
        ref = weakref.ref(frame)
        self.assertEqual(detector.update(frame), (None, None))
        del frame
        self.assertIsNone(ref())
        copy = deepcopy(detector)
        self.assertEqual(copy.update(_frame()), (8, None))
        self.assertEqual(detector.update(_frame(color="black")), (None, None))
        self.assertEqual(detector.update(_frame()), (None, None))
        self.assertEqual(detector.update(_frame()), (8, None))
        self.run.return_value.stdout = b"11"
        self.assertEqual(detector.update(_frame("11")), (None, None))
        self.assertEqual(detector.update(_frame("11")), (11, None))
        self.assertEqual(detector.update(_frame("11")), (11, None))

    @patch("notes.number.monotonic", side_effect=[0, 1.5, 3.001, 3.251])
    def test_confirmation_expires_after_long_gap_without_reusing_ocr(self, clock):
        detector = NumberDetector()
        self.run.return_value.stdout = b"8"
        for expected in (None, 8, None, 8):
            self.assertEqual(detector.update(_frame()), (expected, None))
        self.assertEqual(self.run.call_count, 4)

    def test_invalid_frames_and_missing_tool(self):
        closed = _frame()
        closed.close()
        for frame in (None, closed, _frame().convert("L")):
            with self.assertRaisesRegex(ValueError, "画面"):
                read_number(frame)
        self.which.return_value = None
        with self.assertRaisesRegex(ValueError, "未找到 Tesseract"):
            NumberDetector()
        with self.assertRaisesRegex(ValueError, "未找到 Tesseract"):
            read_number(_frame())

    @patch("notes.number.monotonic", side_effect=range(9))
    def test_ocr_errors_break_streak(self, clock):
        detector = NumberDetector()
        self.run.return_value.stdout = b"8"
        for error in (subprocess.TimeoutExpired([], 2), OSError("private path"),
                      subprocess.CalledProcessError(1, [])):
            detector.update(_frame())
            self.run.side_effect = error
            with self.assertRaisesRegex(ValueError, "号码识别") as caught:
                detector.update(_frame())
            self.assertNotIn("private", str(caught.exception))
            self.run.side_effect = None
            self.assertEqual(detector.update(_frame()), (None, None))

    @patch("notes.number.monotonic", side_effect=[i / 4 for i in range(41)])
    @patch("notes.number._digits", wraps=_digits)
    def test_stable_speech_rechecks_ocr_without_skipping_labels(self, digits, clock):
        self.run.return_value.stdout = b"11"
        detector = NumberDetector()
        frame = _frame("11", -117, election=True)
        for i in range(40):
            self.assertEqual(detector.update(frame), (11 if i else None, None))
            self.assertEqual(detector.confirmed_kind, "election" if i else None)
        self.assertEqual(digits.call_count, 40)
        self.assertEqual(self.run.call_count, 11)
        # 单帧接口和其他会话不借用本次确认。
        self.assertEqual(read_number(frame), 11)
        self.assertEqual(NumberDetector().update(frame), (None, None))
        self.assertEqual(self.run.call_count, 13)

    @patch("notes.number.monotonic", return_value=1)
    def test_pixel_change_kind_switch_and_interrupted_streak(self, clock):
        self.run.return_value.stdout = b"8"
        frame = _frame()
        changed = frame.copy()
        point = (497, 1561)
        changed.putpixel(point, (0, 0, 0) if min(frame.getpixel(point)) > 190 else (255, 255, 255))
        detector = NumberDetector()
        for image, expected, calls in [(frame, None, 1), (frame, 8, 2), (frame, 8, 2),
                                       (changed, 8, 3), (changed, 8, 4), (changed, 8, 4),
                                       (_frame(election=True), None, 5),
                                       (_frame(election=True), 8, 6),
                                       (_frame(election=True), 8, 6)]:
            self.assertEqual(detector.update(image), (expected, None))
            self.assertEqual(self.run.call_count, calls)
        damaged = _frame(election=True)
        damaged.paste("black", (836, 1536, 879, 1586))
        self.assertEqual(detector.update(damaged), (None, None))
        self.assertIsNone(detector.confirmed_kind)
        self.assertEqual(detector.update(_frame(election=True)), (None, None))
        self.assertEqual(detector.update(_frame(election=True)), (8, None))
        self.assertEqual(self.run.call_count, 8)

    @patch("notes.number.monotonic", side_effect=[0, .25, .5, 1.25, 1.5, 1.75, 2, 2.75, 3, 3.25])
    def test_recheck_disagreement_and_timeout_require_two_new_readings(self, clock):
        detector = NumberDetector()
        self.run.return_value.stdout = b"8"
        frame = _frame()
        for expected in (None, 8, 8):
            self.assertEqual(detector.update(frame), (expected, None))
        self.run.return_value.stdout = b"3"
        for expected in (None, 3, 3, 3):
            self.assertEqual(detector.update(frame), (expected, None))
        self.run.side_effect = subprocess.TimeoutExpired([], 2)
        with self.assertRaisesRegex(ValueError, "号码识别超时"):
            detector.update(frame)
        self.assertIsNone(detector.confirmed_kind)
        self.run.side_effect = None
        self.assertEqual(detector.update(frame), (None, None))
        self.assertEqual(detector.update(frame), (3, None))
        self.assertEqual(self.run.call_count, 7)
