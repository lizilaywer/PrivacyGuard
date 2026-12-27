# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Controlled offsets on scan masks and the PDF canvas's logical coordinates."""

import unittest
from types import SimpleNamespace

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication

from privacyguard.ocr.mask_adjustment import adjust_scan_mask
from privacyguard.ui.widgets import SinglePageCanvas
from privacyguard.workers.ocr_worker import OCRWorker


class ScanCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.image = np.full((60, 140, 3), 255, np.uint8)
        self.image[23:37, 48:72] = 0
        self.bounds = (20, 10, 20, 10)

    def test_adjustments_in_points_apply_once_after_scaling(self):
        for x, w, ratio, expected in [
            (1, 0, 0, (19, 10, 20, 10)), (-1, 0, 0, (21, 10, 20, 10)),
            (0, 2, 0, (20, 10, 18, 10)), (0, -2, 0, (20, 10, 22, 10)),
            (1, 1, 0.1, (20, 10.3, 17, 9.4)), (0, 0, -0.1, (19, 9.7, 22, 10.6)),
        ]:
            with self.subTest(params=(x, w, ratio)):
                rect, review = adjust_scan_mask(self.bounds, self.image, 2, x, w, ratio, measured=True)
                self.assertFalse(review)
                np.testing.assert_allclose(rect, expected)

    def test_unsafe_shift_shrink_or_neighbouring_ink_keeps_original(self):
        self.image[29, 85] = (0, 0, 210)  # neighbouring red print
        for x, w, ratio in [(5, 0, 0), (-5, 0, 0), (0, 12, 0), (0, -4, 0), (0, 0, .5),
                            (0, 0, float("nan")), (float("inf"), 0, 0)]:
            with self.subTest(params=(x, w, ratio)):
                self.assertEqual(adjust_scan_mask(self.bounds, self.image, 2, x, w, ratio, measured=True),
                                 (self.bounds, True))

    def test_faint_stroke_or_unreliable_measurement_blocks_shrinking(self):
        for image, measured in [(None, True), (self.image, False)]:
            self.assertEqual(adjust_scan_mask(self.bounds, image, 2, 0, 1, 0, measured=measured),
                             (self.bounds, True))
        self.image[28, 79] = (240, 251, 251)
        self.assertEqual(adjust_scan_mask(self.bounds, self.image, 2, 0, 1, 0, measured=True),
                         (self.bounds, True))

    def test_unmeasurable_legacy_estimate_does_not_get_shrunk_first(self):
        original = OCRWorker("", [], False, "", 1, 0, 0)
        adjusted = OCRWorker("", [], False, "", 1, 3, 4, box_adjust_ratio=.3)
        for image in (None, np.full((30, 56, 3), 255, np.uint8)):
            for width in (39, 50):
                with self.subTest(no_image=image is None, width=width):
                    box = [[1, 1], [width, 1], [width, 18], [1, 18]]
                    args = (box, "提交材料", (2, 4), image)
                    expected = original.calculate_sub_rect(*args)
                    self.assertIsNotNone(expected)
                    self.assertEqual(adjusted.calculate_sub_rect(*args), expected)
                    self.assertTrue(adjusted._alignment_review)

    def test_two_character_match_keeps_all_ink_at_each_scale(self):
        image = np.full((44, 180, 3), 255, np.uint8)
        for i in range(7):
            left = 10 + 22 * i
            image[12:32, left + 3:left + 19] = 0
            image[14:30, left + 5:left + 17] = 255
        box = [[10, 10], [164, 10], [164, 34], [10, 34]]
        for scale in (1, 1.5, 2):
            for x, w, ratio in [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 15, 0), (0, 0, .5)]:
                with self.subTest(scale=scale, params=(x, w, ratio)):
                    worker = OCRWorker("", [], False, "", scale, x, w, box_adjust_ratio=ratio)
                    area = worker.calculate_sub_rect(box, "请提交材料原件", (3, 5), img_region=image)
                    self.assertLessEqual(area.left() * scale, 79)
                    self.assertGreaterEqual(area.right() * scale, 117)
                    self.assertLessEqual(area.top() * scale, 12)
                    self.assertGreaterEqual(area.bottom() * scale, 32)
                    self.assertGreaterEqual(area.left() * scale, 73)
                    self.assertLessEqual(area.right() * scale, 123)
                    if w == 15 or ratio == .5:
                        self.assertTrue(worker._alignment_review)


class MaskPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-mask-tests"])

    def setUp(self):
        self.canvas = SinglePageCanvas()
        self.canvas.resize(160, 100)
        self.page = QPixmap(160, 100)
        self.page.fill(Qt.GlobalColor.white)

    def test_painted_areas_match_pdf_units_at_different_zoom_and_density(self):
        for zoom in (.5, 1, 1.5, 2):
            for density in (1, 2):
                with self.subTest(zoom=zoom, density=density):
                    self.canvas.update_content(self.page, zoom, [QRectF(20, 20, 20, 12)], [QRectF(50, 20, 20, 12)])
                    image = QImage(160 * density, 100 * density, QImage.Format.Format_RGB32)
                    image.setDevicePixelRatio(density)
                    self.canvas.render(image)
                    factor = zoom * density
                    for left in (20, 50):
                        x, y = int(left * factor), int(20 * factor)
                        w, h = int(20 * factor), int(12 * factor)
                        self.assertEqual(image.pixelColor(x, y).red(), 0)
                        self.assertEqual(image.pixelColor(x+w-1, y+h-1).red(), 0)
                        for px, py in [(x-1, y), (x+w, y), (x, y-1), (x, y+h)]:
                            self.assertEqual(image.pixelColor(px, py).red(), 255)

    def test_drag_and_right_click_keep_independent_coordinates(self):
        c = self.canvas
        c.update_content(self.page, 2, [QRectF(10, 10, 20, 15)], [])
        events = []
        c.rect_added.connect(lambda page, rect: events.append(rect))
        c.rect_removed.connect(lambda page, i, manual: events.append(manual))

        def mouse(x, y, button=Qt.MouseButton.LeftButton):
            return SimpleNamespace(position=lambda: QPointF(x, y), button=lambda: button)

        c.mousePressEvent(mouse(60, 50))
        c.mouseMoveEvent(mouse(20, 20))
        c.mouseReleaseEvent(mouse(20, 20))
        self.assertEqual(events, [QRectF(10, 10, 20, 15)])
        c.mousePressEvent(mouse(17, 30, Qt.MouseButton.RightButton))
        self.assertEqual(len(events), 1)
        for _ in range(2):
            c.mousePressEvent(mouse(18.5, 30, Qt.MouseButton.RightButton))
        self.assertEqual(events[1:], [True, False])
