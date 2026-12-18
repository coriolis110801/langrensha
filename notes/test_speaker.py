"""只用内存合成标志验证发言座位识别。"""

import unittest
import weakref

from PIL import Image, ImageDraw

from notes.speaker import Detector

_POINTS = [[x, (i + 1) / 7] for x in (0.1, 0.9) for i in range(6)]
_SIZE = 0.05


def _frame(*seats, shift=(0, 0), size=_SIZE, color="#50f198"):
    image = Image.new("RGB", (480, 960), "#20252b")
    draw = ImageDraw.Draw(image)
    r = round(image.width * size * 0.45)
    for seat in seats:
        u, v = _POINTS[seat - 1]
        x = round(u * image.width) + shift[0]
        y = round(v * image.height) + shift[1]
        # 两列分别朝向画面中央的三角标志。
        dx = r if u < 0.5 else -r
        draw.polygon([(x - dx, y - r), (x + dx, y), (x - dx, y + r)], fill=color)
    return image


class SpeakerTests(unittest.TestCase):
    def test_each_seat_needs_two_hits_then_stays_confirmed(self):
        detector = Detector(_frame(1), _POINTS, 1, _SIZE)
        for seat in range(1, 13):
            with self.subTest(seat=seat):
                self.assertIsNone(detector.update(_frame(seat))[0])
                shifted = _frame(seat, shift=(3, -4)).resize((720, 1440))
                for frame in (shifted, _frame(seat)):
                    result, score = detector.update(frame)
                    self.assertEqual(result, seat)
                    self.assertIsInstance(score, float)
                    self.assertTrue(0 <= score <= 1)

    def test_blank_flash_and_multiple_lights_cancel_immediately(self):
        detector = Detector(_frame(12), _POINTS, 12, _SIZE)
        for interruption in (_frame(), _frame(1, 12), _frame(2), _frame(12, color="#363c46"),
                             _frame(12).resize((480, 810))):
            with self.subTest(interruption=interruption):
                frames = [_frame(12), _frame(12), interruption, _frame(12), _frame(12), _frame()]
                self.assertEqual([detector.update(f)[0] for f in frames], [None, 12, None, None, 12, None])
        self.assertEqual(detector.update(_frame()), (None, 0.0))

    def test_two_seats_and_size_limits(self):
        for size in (0.015, 0.10):
            detector = Detector(_frame(1, size=size), [_POINTS[0], _POINTS[-1]], 1, size)
            frame = _frame(12, size=size, shift=(-2, 2)).resize((400, 800))
            self.assertIsNone(detector.update(frame)[0])
            self.assertEqual(detector.update(frame)[0], 2)

    def test_edge_and_solid_marker(self):
        points = [[0.05, 0.5], [0.95, 0.5]]
        frame = Image.new("RGB", (240, 480), "white")
        ImageDraw.Draw(frame).rectangle((0, 228, 23, 251), fill="red")
        detector = Detector(frame, points, 1, 0.10)
        for color in ("white", "blue"):
            other = Image.new("RGB", frame.size, "white")
            ImageDraw.Draw(other).rectangle((0, 228, 23, 251), fill=color)
            for _ in range(2):
                self.assertIsNone(detector.update(other)[0])
        mirrored = frame.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        self.assertIsNone(detector.update(mirrored)[0])
        self.assertEqual(detector.update(mirrored)[0], 2)

    def test_unusable_calibration(self):
        for frame in (_frame(), _frame(2), _frame(1, color="#22262c")):
            with self.assertRaisesRegex(ValueError, "对比度"):
                Detector(frame, _POINTS, 1, _SIZE)
        with self.assertRaisesRegex(ValueError, "不唯一"):
            Detector(_frame(1, 11), _POINTS, 1, _SIZE)

    def test_invalid_parameters(self):
        frame = _frame(1)
        for points in (None, [], [_POINTS[0]], _POINTS * 2, _POINTS[:2] * 2,
                       [[], [1, 2]], [[0.1, 0.1], "xy"], [_POINTS[0], [0.5, float("nan")]],
                       [_POINTS[0], [True, 0.4]], [_POINTS[0], [-0.1, 0.4]]):
            with self.assertRaisesRegex(ValueError, "[一-龥]"):
                Detector(frame, points, 1, _SIZE)
        for active in (None, True, 1.0, 0, 13):
            with self.assertRaisesRegex(ValueError, "座号"):
                Detector(frame, _POINTS, active, _SIZE)
        for size in (None, "0.05", True, float("nan"), 0.014, 0.101):
            with self.assertRaisesRegex(ValueError, "边长"):
                Detector(frame, _POINTS, 1, size)

    def test_invalid_frame_breaks_streak(self):
        detector = Detector(_frame(1), _POINTS, 1, _SIZE)
        closed = _frame(1)
        closed.close()
        for bad in (closed, None, _frame().convert("L")):
            detector.update(_frame(1))
            with self.assertRaisesRegex(ValueError, "画面"):
                detector.update(bad)
            self.assertIsNone(detector.update(_frame(1))[0])

    def test_does_not_retain_frames_or_depend_on_mutable_input(self):
        points = [point.copy() for point in _POINTS]
        calibration, update = _frame(4), _frame(10)
        refs = weakref.ref(calibration), weakref.ref(update)
        detector = Detector(calibration, points, 4, _SIZE)
        points[9].clear()
        detector.update(update)
        del calibration, update
        self.assertTrue(all(ref() is None for ref in refs))
        self.assertEqual(detector.update(_frame(10))[0], 10)
