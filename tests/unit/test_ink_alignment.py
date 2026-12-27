# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic pixel boundaries, clip budgets, and OCR error reporting."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import fitz
import numpy as np

from privacyguard.ocr.ink_alignment import ink_sub_rect
from privacyguard.ocr.mixed_pdf import (
    checked_image_clips,
    collect_embedded_image_clip_rects,
    collect_image_block_ocr_hits,
)
from privacyguard.ocr.search_content import ocr_search_regions
from privacyguard.utils.review_decisions import scan_notice
from privacyguard.workers.ocr_worker import OCRWorker


class InkTests(unittest.TestCase):
    def test_digits_use_real_gaps_among_punctuation_and_reject_partial_numbers(self):
        from privacyguard.ocr.ink_alignment import _digit_run

        proj = np.zeros(244, dtype=int)
        proj[20:36] = 8
        for i, c in enumerate("11101010202"):
            x = 57 + 12 * i
            width = 5 if c == "1" else 9
            proj[x : x + width] = 12
        # A small punctuation mark is also a separate island of ink.
        proj[189:193] = 2
        proj[209:229] = 8
        text = "号11101010202，甲"
        self.assertEqual(_digit_run(text, (1, 12), proj, 22, 51, 173, False), (57, 186))
        self.assertIsNone(_digit_run(text, (1, 10), proj, 22, 51, 173, False))
        self.assertIsNone(_digit_run(text, (2, 12), proj, 22, 51, 173, False))
        proj[57:67] = 0
        self.assertIsNone(_digit_run(text, (1, 12), proj, 22, 51, 173, False))

    def test_overprinted_line_requires_review_but_a_red_word_is_still_text(self):
        box = [[8, 12], [167, 12], [167, 40], [8, 40]]
        for case in ("ordinary", "edge", "stamp"):
            with self.subTest(case=case):
                image = np.full((54, 180, 3), 255, np.uint8)
                for i in range(7):
                    x = 10 + i * 22
                    color = (0, 0, 215) if case != "stamp" and 2 <= i < 5 else (0, 0, 0)
                    image[14:36, x + 2 : x + 20] = color
                    image[16:34, x + 4 : x + 18] = 255
                if case == "stamp":
                    image[:, 143:148] = (50, 44, 214)
                if case == "edge":
                    image[:, 64:69] = (50, 44, 214)
                (x, y, w, h), review = ink_sub_rect(box, "甲乙丙丁戊己庚", (2, 5), image, 1)
                self.assertLessEqual(x, 56)
                self.assertGreaterEqual(x + w, 118)
                self.assertGreater(x, 49)
                self.assertLess(x + w, 124)
                self.assertLessEqual(y, 14)
                self.assertGreaterEqual(y + h, 36)
                if case != "ordinary":
                    self.assertTrue(review)

    def test_tight_and_slanted_boxes_keep_strokes_and_ignore_next_row(self):
        for slope in (0, 0.052, -0.058):
            for shrink in (-2, 2):
                with self.subTest(slope=slope, shrink=shrink):
                    image = np.full((82, 225, 3), 255, np.uint8)
                    target = np.zeros(image.shape[:2], bool)
                    others = target.copy()
                    for col in range(12, 212):
                        if (col - 12) % 20 in (0, 1, 18, 19):
                            continue
                        y = round(31 + (col - 12) * slope)
                        if (col - 12) % 20 in (2, 3, 16, 17):
                            image[y : y + 18, col] = 0
                        else:
                            image[y : y + 2, col] = 0
                            image[y + 16 : y + 18, col] = 0
                        if 72 <= col < 132:
                            target[y : y + 18, col] = image[y : y + 18, col, 0] == 0
                        if shrink < 0:
                            others[y - 15 : y - 4, col] = True
                            others[y + 22 : y + 33, col] = True
                    image[others] = 0
                    box = [
                        [12, 31 + shrink],
                        [212, 31 + shrink + 200 * slope],
                        [212, 48 - shrink + 200 * slope],
                        [12, 48 - shrink],
                    ]
                    (x, y, width, height), _ = ink_sub_rect(box, "甲乙丙丁戊己庚辛壬癸", (3, 6), image, 1)
                    cover = np.zeros_like(target)
                    cover[int(y) : int(y + height), int(x) : int(x + width)] = True
                    self.assertFalse((target & ~cover).any())
                    self.assertFalse((others & cover).any())

    def test_known_ink_and_adjacent_columns(self):
        for width in (13, 22, 31):
            image = np.full((50, 10 + width * 7, 3), 255, np.uint8)
            for i in range(7):
                start = 5 + i * width
                image[9 : 9 + width, start + 2 : start + width - 2] = 0
                image[11 : 7 + width, start + 4 : start + width - 4] = 255
            stop = image.shape[1] - 5
            box = [[5, 9], [stop, 9], [stop, 9 + width], [5, 9 + width]]
            for scale in (1.5, 2):
                result = ink_sub_rect(box, "原告刘德华到庭", (2, 5), image, scale)
                self.assertIsNotNone(result)
                (x, y, w, h), _ = result
                self.assertLessEqual(scale * x, 5 + width * 2 + 2)
                self.assertGreaterEqual(scale * x, 5 + width * 2 - 2)
                self.assertGreaterEqual(scale * (x + w), 5 + width * 5 - 2)
                self.assertLessEqual(scale * (x + w), 5 + width * 5 + 2)
                self.assertLessEqual(scale * y, 9)
                self.assertGreaterEqual(scale * (y + h), 9 + width)

    def test_single_character_and_number_do_not_shrink(self):
        img = np.full((40, 220, 3), 255, np.uint8)
        for i in range(11):
            img[8:32, 53 + i * 14 : 60 + i * 14] = 0
        img[8:32, 25:40] = 0
        x, y, w, h = ink_sub_rect([[41, 6], [203, 6], [203, 34], [41, 34]], "13800001234", (0, 11), img, 1)[0]
        self.assertTrue(40 <= x <= 53 and x + w >= 200 and y <= 8 and y + h >= 32)
        x, y, w, h = ink_sub_rect([[22, 6], [42, 6], [42, 34], [22, 34]], "华", (0, 1), img, 1)[0]
        self.assertGreaterEqual(h, 24)
        self.assertTrue(x <= 25 and x + w >= 40)

    def test_malformed_or_empty_returns_to_legacy_estimator(self):
        for box in ([], [[0, 0]] * 4, [[0, 0], [40, 0], [40, 10], [0, 10]], [[np.inf, 0]] * 4):
            self.assertIsNone(ink_sub_rect(box, "李四", (0, 2), np.zeros((10, 10, 3), np.uint8), 2))

    def test_explicit_adjustments_still_locate_the_phrase_before_calibration(self):
        for key, expected in [
            ("off_x", (2.9, 2, 13, 10)),
            ("off_w", (3, 2, 12.9, 10)),
            ("box_adjust_ratio", (3.65, 2.3, 11.7, 9.4)),
        ]:
            worker = OCRWorker("", [], False, "", 1, 0, 0)
            setattr(worker, key, 0.1)
            image = np.full((16, 40, 3), 255, np.uint8)
            image[4:10, 6:13] = 0
            box = [[1, 0], [32, 0], [32, 12], [1, 12]]
            with patch("privacyguard.ocr.ink_alignment.ink_sub_rect",
                       return_value=((3, 2, 13, 10), False)) as align:
                rect = worker.calculate_sub_rect(box, "李四", (0, 1), img_region=image)
                align.assert_called_once_with(box, "李四", (0, 1), image, 1)
                self.assertFalse(worker._alignment_review)
                np.testing.assert_allclose(rect.getRect(), expected)

    def test_short_banner_included_and_large_clip_not_allocated(self):
        banner = (7.2, 15.9, 217.2, 35.9)
        data = {"blocks": [{"type": 1, "bbox": bbox} for bbox in (banner, banner, (0, 0, 6, 6))]}
        self.assertEqual(collect_embedded_image_clip_rects(data), [banner])
        issues = []
        areas = checked_image_clips(fitz.Rect(0, 0, 10000, 10000), [(0, 0, 9000, 9000), banner], 2, issues.append)
        self.assertTrue(issues)
        self.assertEqual(len(areas), 1)
        self.assertAlmostEqual(areas[0][0], 7.2, places=4)

    def test_bad_position_warns_and_fractional_origin_uses_device_pixels(self):
        img = np.full((12, 64, 3), 255, np.uint8)
        img[:4, :, 0] = 0
        issues = []
        seen = []

        def use_image(box, text, span, image):
            return None if text == "ZERO" else 3

        with patch("privacyguard.ocr.mixed_pdf.render_pdf_clip_to_bgr", return_value=img):
            collect_image_block_ocr_hits(
                None,
                ["OK|ZERO"],
                2,
                lambda arr: [([0] * 4, "ZERO"), ([0] * 4, "OK")],
                use_image,
                lambda r, c: seen.append(c) or r,
                image_clip_rects=[(11.35, 20.8, 42.9, 26.4)],
                on_position_failure=lambda: issues.append(1),
            )
        self.assertEqual(seen, [(11, 20.5, 43, 26.5)])
        self.assertEqual(issues, [1])

    def test_partial_search_keeps_other_regions_and_records_problem(self):
        doc = fitz.open()
        with doc:
            p = doc.new_page()
            img = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 60), False)
            img.clear_with(200)
            for top in (10, 100):
                p.insert_image(fitz.Rect(0, top, 60, top + 60), pixmap=img)
            engine = SimpleNamespace(
                recognize=unittest.mock.Mock(
                    side_effect=[
                        RuntimeError("ignored"),
                        [SimpleNamespace(text="OK", confidence=0.95, box=[[5, 5], [40, 5], [40, 25], [5, 25]])],
                    ]
                )
            )
            issues = []
            value, _ = ocr_search_regions(p, engine, True, issues=issues)
            self.assertTrue(issues)
            self.assertEqual(value, "OK")
            self.assertNotIn("ignored", str(issues))

    def test_unreliable_applied_mask_and_inert_proposal_are_distinct(self):
        data = {0: {"_pending": [{"group": "test"}, {"group": "test"}], "ocr": [{"review_hint": "图片框边界不确定"}]}}
        message = scan_notice(data)
        self.assertIn("1 处跨行", message)
        self.assertIn("1 处图片", message)
