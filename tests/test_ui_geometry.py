"""Synthetic work areas; no physical monitor is read."""

import unittest

from PySide6.QtCore import QMargins, QRect

from ui.geometry import calculate_window_geometry


class WindowGeometryTests(unittest.TestCase):
    def test_desired_client_size_when_space_allows(self):
        geometry = calculate_window_geometry(QRect(0, 0, 1920, 1080))
        self.assertEqual((geometry.width, geometry.height), (1200, 760))
        self.assertEqual((geometry.minimum_width, geometry.minimum_height), (720, 480))

    def test_reduces_both_dimensions_for_small_work_area(self):
        geometry = calculate_window_geometry(QRect(0, 0, 1024, 600))
        self.assertLess(geometry.width, 1200)
        self.assertLess(geometry.height, 760)

    def test_simulated_work_areas_and_monitor_offsets(self):
        for width, height in (
            (1024, 600),
            (1280, 720),
            (1366, 768),
            (1600, 900),
            (1920, 1080),
            (2560, 1440),
            (320, 240),
            (1, 1),
        ):
            for x, y in ((0, 0), (-2560, 40), (1920, -720)):
                with self.subTest(size=(width, height), origin=(x, y)):
                    available = QRect(x, y, width, height)
                    result = calculate_window_geometry(available)
                    self.assertTrue(
                        available.contains(
                            QRect(result.x, result.y, result.width, result.height)
                        )
                    )
                    self.assertLessEqual(result.minimum_width, result.width)
                    self.assertLessEqual(result.minimum_height, result.height)
                    self.assertLessEqual(
                        abs(2 * (result.x - x) + result.width - width), 1
                    )
                    self.assertLessEqual(
                        abs(2 * (result.y - y) + result.height - height), 1
                    )

    def test_native_decoration_is_included_in_bounds_and_centering(self):
        frame = QMargins(8, 31, 8, 8)
        for width, height in ((1024, 600), (1920, 1080), (320, 240)):
            available = QRect(-1280, 30, width, height)
            result = calculate_window_geometry(available, frame)
            outer = QRect(result.x, result.y, result.width + 16, result.height + 39)
            self.assertTrue(available.contains(outer))
            self.assertLessEqual(abs(outer.center().x() - available.center().x()), 1)
            self.assertLessEqual(abs(outer.center().y() - available.center().y()), 1)

    def test_minimum_is_reduced_for_atypically_small_area(self):
        result = calculate_window_geometry(QRect(0, 0, 320, 240))
        self.assertLess(result.minimum_width, 320)
        self.assertLess(result.minimum_height, 240)

    def test_rejects_unusable_geometry(self):
        for area in (QRect(), QRect(0, 0, -1, 600)):
            with self.assertRaises(ValueError):
                calculate_window_geometry(area)
        with self.assertRaises(ValueError):
            calculate_window_geometry(QRect(0, 0, 10, 10), QMargins(8, 31, 8, 8))
