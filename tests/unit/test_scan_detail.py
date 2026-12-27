# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Ink-level regression checks independent of installed fonts and models."""

import unittest
from unittest.mock import Mock

import cv2
import fitz
import numpy as np

from privacyguard.ocr.compact_rows import LineBox, RowBands, measure_pairs
from privacyguard.ocr.glyph_bounds import glyph_bounds, native_bounds
from privacyguard.ocr.scan_detail import ScanDetail, check_patch, verify_patches
from privacyguard.utils.review_decisions import pdf_review_rows, scan_notice
from PyQt6.QtCore import QRectF


def scan():
    image = np.full((104, 152, 3), 255, dtype=np.uint8)
    for y in (12, 40, 68):
        for x in (20, 47, 74, 101):
            image[y:y+24, x:x+22] = 10
            image[y+3:y+21, x+3:x+19] = 255
    return image


class TestGlyphBounds(unittest.TestCase):
    def test_wide_single_character_uses_vertical_gutters_only(self):
        image = np.full((84, 100, 3), 250, dtype=np.uint8)
        image[26:57, 30:61:5] = 35
        image[29:32, 30:61] = 35
        image[25, 48:50] = 70
        bounds = (23, 26, 68.33, 56.67)
        result = native_bounds(image, bounds, "核")
        self.assertLessEqual(result[1], 25)
        self.assertEqual(result[::2], bounds[::2])
        self.assertGreaterEqual(result[3], bounds[3])
        self.assertIsNone(native_bounds(image, (20, 26, 75, 56.67), "核"))
        self.assertIsNone(glyph_bounds(image, bounds, "核"))

    def test_crowded_endpoint_keeps_the_separated_lower_row(self):
        image = np.full((128, 110, 3), 251, dtype=np.uint8)
        for top in (16, 50, 84):
            image[top:top+31, 40:68:4] = 30
            image[top+8:top+10, 40:68] = 20
        bounds = (35.33, 50., 72.67, 92.67)
        measured = native_bounds(image, bounds, "复", pixels_per_point=2)
        self.assertTrue(47 <= measured[1] <= 50)
        self.assertTrue(81 <= measured[3] <= 84)
        # Cutting across a continuous vertical stroke is not supported.
        image[:, 42] = 20
        self.assertIsNone(native_bounds(image, bounds, "复", pixels_per_point=2))

    def test_scale_up_completes_an_inward_facing_partial_pixel(self):
        image = np.full((60, 80, 3), 250, dtype=np.uint8)
        for left in (12, 30, 47):
            image[18:34, left:left+15:3] = 35
            image[22:24, left:left+15] = 10
        image[28:30, 42:45] = np.array([68, 112, 136], dtype=np.uint8)[None, :, None]
        image[28:30, 45] = 206
        image[18:20, 45:48] = 60
        bounds = (11.4, 17.3, 44.55, 36.4)
        # A second stroke runs into the same column without a gradient.
        # Keep an ambiguous cut, then remove that conflict and check both sides.
        self.assertEqual(native_bounds(image, bounds, "原件", pixels_per_point=1.1)[2], bounds[2])
        image[22:24, 44] = 235
        result = native_bounds(image, bounds, "原件", pixels_per_point=1.1)
        self.assertEqual(result[2], 45)
        flipped = (80-bounds[2], bounds[1], 80-bounds[0], bounds[3])
        self.assertEqual(native_bounds(image[:, ::-1], flipped, "原件", pixels_per_point=1.1)[0], 35)

    def test_outer_noise_and_adjacent_rows(self):
        image = scan()
        image[35, 10] = 25
        image[68, 131] = 25
        expected = (46, 39, 97, 65)
        for original in ((45, 37, 98, 66), (45, 34, 98, 70), (45, 39, 98, 65)):
            with self.subTest(box=original):
                self.assertEqual(glyph_bounds(image, original, "材料"), expected)

    def test_detached_stroke_is_not_a_neighbour(self):
        image = scan()
        image[39:43, 46:98] = 255
        image[39, 51:58] = 120
        bounds = (46, 38, 98, 65)
        result = glyph_bounds(image, bounds, "材料") or bounds
        self.assertLessEqual(result[1], 39)
        self.assertGreaterEqual(result[3], 64)

    def test_tall_detection_has_proven_ink_in_both_adjacent_rows(self):
        image = np.full((170, 170, 3), 255, dtype=np.uint8)
        for y in (30, 67, 104):
            for x in (51, 87):
                image[y:y+33, x:x+32:5] = 20
                image[y+6:y+8, x:x+32] = 20
        rect = native_bounds(image, (49, 54, 121, 113), "材料")
        self.assertTrue(63 <= rect[1] <= 67)
        self.assertTrue(100 <= rect[3] <= 104)

    def test_native_gap_after_a_truncated_bold_stroke(self):
        image = np.full((108, 150, 3), 255, dtype=np.uint8)
        for x in (16, 48, 80, 112):
            image[40:72, x:x+31:6] = 20
            image[54:57, x:x+31] = 20
        rect = native_bounds(image, (47, 39, 104, 73), "材料")
        self.assertGreaterEqual(rect[2], 111)
        self.assertLessEqual(rect[2], 112)

    def test_faint_edge_and_tight_native_cut(self):
        image = scan()
        image[46:50, 96] = 180
        result = native_bounds(image, (46, 40, 96, 64), "材料")
        self.assertGreaterEqual(result[2], 97)
        self.assertEqual(result[1], 40)
        self.assertEqual(result[3], 64)
        self.assertLess(result[2], 101)

    def test_colour_numeric_and_blank_fallback(self):
        image = scan()
        rect = (44, 34, 98, 70)
        self.assertIsNone(glyph_bounds(image, rect, "2025"))
        self.assertIsNone(glyph_bounds(image, rect, "A1"))
        self.assertIsNone(glyph_bounds(image, (1, 2, 53, 30), "材料"))
        image[:, 48:57] = [10, 10, 200]
        self.assertIsNone(glyph_bounds(image, rect, "材料"))
        image.fill(225)
        self.assertIsNone(glyph_bounds(image, rect, "材料"))

    def test_original_image_grid_and_bounded_renders(self):
        with fitz.open() as doc:
            page = doc.new_page(width=150, height=100)
            area = fitz.Rect(10.25, 14.25, 86.25, 66.25)
            page.insert_image(area, stream=cv2.imencode(".png", scan())[1].tobytes())
            page_dict = page.get_text("dict")
            bounds = (32.75, 32.75, 59.25, 47.25)
            detail = ScanDetail(page_dict)
            expected = (33.5, 34, 58.5, 46.5)
            for a, b in zip(detail.locate(page, bounds, "材料"), expected):
                self.assertAlmostEqual(a, b, places=3)
            detail.remaining = 10
            self.assertIsNone(detail.locate(page, bounds, "材料"))
            self.assertIsNone(ScanDetail(page_dict, 90).locate(page, bounds, "材料"))
            page_dict["blocks"] *= 2
            self.assertIsNone(ScanDetail(page_dict).locate(page, bounds, "材料"))

    def test_disagreement_cannot_remove_or_replace_hit(self):
        image = scan()
        crossed, crop = check_patch(image, (48, 39, 97, 65))
        self.assertTrue(crossed)
        self.assertFalse(np.shares_memory(image, crop))
        engine = Mock()
        hit = {"replace_text": "甲"}
        probes = [(crop, "材料", hit)]
        engine.recognize_lines.return_value = [("别的", .99)]
        verify_patches(engine, probes, lambda: True)
        engine.recognize_lines.assert_not_called()
        verify_patches(engine, probes, lambda: False)
        self.assertIn("核对", hit.pop("review_hint"))
        self.assertEqual(hit, {"replace_text": "甲"})
        engine.recognize_lines.side_effect = ValueError()
        verify_patches(engine, probes, lambda: False)
        self.assertIn("未完成", hit["review_hint"])
        self.assertEqual(hit["replace_text"], "甲")
        entry = {"ocr": [dict(hit, rect=QRectF(1, 2, 3, 4))], "manual": []}
        self.assertIn("图片定位", scan_notice({0: entry}))
        self.assertTrue(next(pdf_review_rows(0, entry))["check_bounds"])
        with unittest.mock.patch("privacyguard.ocr.scan_detail.cv2.resize", side_effect=cv2.error()):
            verify_patches(engine, probes, lambda: False)
            self.assertIn("未完成", hit["review_hint"])

    def test_one_short_line_needs_neighbours_and_gutters(self):
        image = np.full((132, 300, 3), 255, dtype=np.uint8)
        boxes = []
        for i in range(4):
            y = 15+i*24
            n = 1 if i == 2 else 10
            for x in range(15, 15+n*24, 24):
                image[y:y+23, x:x+16] = 0
            boxes.append(LineBox(i, 15, y-3, 15+n*24, y+27, 24, .99, False, n == 1))
        image[62:64, 203] = 0
        def measured(rows):
            bands = RowBands()
            measure_pairs(image, rows, bands)
            return bands.paired
        self.assertEqual(set(measured(boxes)), {1, 2})
        self.assertFalse(measured(boxes[1:]))
        image[46:77, 125] = 0
        self.assertFalse(measured(boxes))
