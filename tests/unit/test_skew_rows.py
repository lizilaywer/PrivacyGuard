# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Slanted scan layouts, using mock OCR records and known source pixels."""

import unittest
from unittest.mock import Mock, patch

import cv2
import fitz
import numpy as np

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.line_wrap import WrapMatcher, image_dividers
from privacyguard.ocr.mixed_pdf import iter_ocr_records
from privacyguard.ocr.scan_lines import row_bands
from privacyguard.ocr.search_content import cache_result, ocr_search_regions
from privacyguard.ocr.wrapped_search import cached_wraps, line_part
from privacyguard.utils.literal_keywords import compile_keyword_patterns
from privacyguard.workers.ocr_worker import OCRWorker


def _page(slope=.052, *, short=False, rule=None, extra_gap=0):
    image = np.full((144, 320, 3), 255, dtype=np.uint8)
    words = ["工作人员将进行核查并出具回执", "收到通知后请务必在期限内提",
             "交" if short else "交有关证明文件并办理登记手续", "如需帮助请咨询窗口工作人员"]
    rows = []
    for i, text in enumerate(words):
        y = 28+25*i + (extra_gap if i >= 2 else 0)
        right = 20+20*len(text)
        for x in range(20, right, 20):
            image[y-9:y+9, x+2:x+18:4] = 15
            image[y-3:y+1, x+2:x+18] = 15
        box = [[x, v+slope*(x-160)] for x, v in
               ((20, y-11), (right, y-11), (right, y+11), (20, y+11))]
        rows.append(OCRResult(text, box, [], .99, "rapidocr"))
    if rule == "horizontal":
        image[65:67, 10:310] = 15
    if rule == "vertical":
        image[42:90, 139:141] = 15
    matrix = np.float32([[1, 0, 0], [slope, 1, -160*slope]])
    return cv2.warpAffine(image, matrix, (320, 144), borderValue=(255,)*3), rows


class SkewedRows(unittest.TestCase):
    def setUp(self):
        self.matcher = WrapMatcher(compile_keyword_patterns(["提交"]))

    def find(self, image, rows, **kwargs):
        return self.matcher.image(list(iter_ocr_records(rows)), (16, 20, 176, 92),
                                  2, line_part, bands=row_bands(image, rows), **kwargs)

    def test_new_candidate_keeps_source_coordinates_and_requires_confirmation(self):
        for slope, short in ((.052, True), (-.052, False), (.03, False)):
            image, rows = _page(slope, short=short)
            with self.subTest(slope=slope):
                self.assertFalse(self.matcher.image(list(iter_ocr_records(rows)),
                                                    (16, 20, 176, 92), 2, line_part))
                match, = self.find(image, rows)
                self.assertAlmostEqual(match.parts[0].y0, 20+min(y for _, y in rows[1].box)/2, places=4)
                self.assertAlmostEqual(match.parts[1].y1, 20+max(y for _, y in rows[2].box)/2, places=4)
                self.assertEqual({h["status"] for h in match.masks({})}, {"suggested"})
                self.assertFalse(self.find(image, rows, blocked=lambda a, b: True))
                self.assertFalse(self.find(image, rows, dividers=((52, 18, 155),)))

    def test_disagreement_low_confidence_and_ruling_veto(self):
        for rule in ("vertical", "horizontal"):
            self.assertFalse(self.find(*_page(rule=rule)))
        image, rows = _page()
        rows[0].box = _page(-.052)[1][0].box
        self.assertFalse(self.find(image, rows))
        image, rows = _page()
        rows[2].confidence = .91
        self.assertFalse(self.find(image, rows))
        self.assertFalse(self.find(image, rows[1:3]))

    def test_tall_row_needs_independent_slope_votes_and_a_clear_gap(self):
        for rule in (None, "horizontal", "vertical"):
            image, rows = _page(rule=rule)
            for i, point in enumerate(rows[1].box):
                point[1] += -5 if i < 2 else 5
            bands = row_bands(image, rows)
            target = bands.skew.get(1)
            self.assertEqual(bool(target and target.successor == 2), rule is None)
            rows[1].confidence = .94
            target = row_bands(image, rows).skew.get(1)
            self.assertFalse(target and target.successor == 2)

    def test_overlapping_initial_only_supports_an_existing_skew_successor(self):
        from privacyguard.ocr.line_wrap import Row, _wrap_pairs
        from privacyguard.ocr.skew_rows import SkewBand

        def row(i, text, x, u, y, next_index=None):
            area = fitz.Rect(x, y-4, u, y+20)
            return Row(text, area, area.height, index=i,
                       skew=SkewBand(i, y, y+16, False, next_index))

        rows = [row(0, "核对本页材料及全部填写事项", 20, 228, 8),
                row(1, "申请人应仔细核实材料", 20, 180, 25),
                row(2, "如", 20, 40, 42), row(3, "有异议应按时办理并提", 33, 180, 42, 4),
                row(4, "交相关材料", 20, 100, 59)]

        def pairs(dividers=(), blocked=None):
            return [(a.index, b.index) for a, b, *_ in _wrap_pairs(
                rows, 260, lambda: dividers, blocked, allow_ragged=True)]

        self.assertEqual(pairs().count((3, 4)), 1)
        self.assertNotIn((3, 4), pairs(((58.5, 20, 200),)))
        self.assertNotIn((3, 4), pairs(blocked=lambda a, b: True))
        rows[3].skew = SkewBand(3, 42, 58, False, None)
        self.assertNotIn((3, 4), pairs())

    def test_intervening_row_and_duplicate_layout(self):
        image, rows = _page()
        extra = OCRResult("旁注", [[35, 59], [74, 59], [74, 67], [35, 67]], [], .85, "rapidocr")
        self.assertFalse(self.find(image, rows+[extra]))
        image, rows = _page(.012)
        self.assertEqual(len(self.find(image, rows)), 1)

    def test_ruling_blocks_even_if_original_pair_would_pass(self):
        for rule in ("horizontal", "vertical"):
            image, rows = _page(.012, rule=rule)
            bands = row_bands(image, rows)
            self.assertTrue(bands.rulings)
            barriers = image_dividers(image, (16, 20, 176, 92), 2, bands=bands)
            self.assertFalse(self.find(image, rows, dividers=barriers))

    def test_slanted_separator_off_centre_in_wide_gap(self):
        for slope in (.03, -.03, .052, -.052):
            image, rows = _page(slope, extra_gap=10)
            self.assertEqual(len(self.find(image, rows)), 1)
            for offset in (-6, 6):
                with self.subTest(slope=slope, offset=offset):
                    ruled = image.copy()
                    centre = 70.5 + offset
                    cv2.line(ruled, (12, int(centre-148*slope)), (308, int(centre+148*slope)), (0, 0, 0))
                    bands = row_bands(ruled, rows)
                    barriers = image_dividers(ruled, (16, 20, 176, 92), 2, bands=bands)
                    self.assertFalse(self.find(ruled, rows, dividers=barriers))

    def test_no_pixel_alignment_without_consensus_or_for_large_page(self):
        image, rows = _page(0)
        with patch("privacyguard.ocr.skew_rows.cv2.remap") as remap:
            self.assertFalse(row_bands(image, rows).skew)
            image, rows = _page()
            self.assertFalse(row_bands(np.broadcast_to(image[:1, :1], (3500, 3500, 3)), rows))
            remap.assert_not_called()

    def test_two_flattened_lines_retain_original_slope_votes(self):
        from dataclasses import replace
        from privacyguard.ocr.scan_lines import _box
        image, rows = _page(.03)
        for i in (0, 3):
            y = 28+25*i
            rows[i] = replace(rows[i], box=_box((20, y-9, 280, y+9), rows[i].box))
        self.assertEqual(row_bands(image, rows).skew[1].successor, 2)
        self.assertEqual(len(self.find(image, rows)), 1)

    def test_unavailable_measurement_retains_a_normal_hit(self):
        with patch("privacyguard.ocr.skew_rows.cv2.remap", side_effect=cv2.error("test")):
            self.assertEqual(len(self.find(*_page(.012))), 1)
            self.assertFalse(self.find(*_page()))

    def test_mixed_image_cache_with_unordered_records(self):
        for rule in (None, "vertical", "horizontal"):
            image, records = _page(rule=rule)
            engine = Mock()
            engine.recognize.return_value = list(reversed(records))
            engine.recognize_lines.side_effect = lambda crops: [("", .1)]*len(crops)
            engine.is_available.return_value = True
            regions = []
            with fitz.open() as doc:
                page = doc.new_page(width=200, height=120)
                page.insert_text((15, 15), "Test")
                page.insert_image(fitz.Rect(16, 20, 176, 92), stream=cv2.imencode(".png", image)[1].tobytes())
                text, spans = ocr_search_regions(page, engine, mixed=True, regions=regions)
                pdf = doc.tobytes()
            cache = {}
            cache_result(cache, 0, dict(text=text, spans=spans, regions=regions))
            with self.subTest(rule=rule):
                matches = cached_wraps(self.matcher, cache[0])
                count = 0 if rule else 1
                self.assertEqual(len(matches), count)
                if not rule:
                    self.assertGreater(cache[0]["_prior_bytes"], 0)
                    self.assertAlmostEqual(matches[0].parts[0].y0, self.find(image, records)[0].parts[0].y0)
                with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=engine):
                    worker = OCRWorker("", [], False, "提交", 2, 0, 0, pdf_bytes=pdf)
                    hits, issues = [], []
                    worker.page_result_signal.connect(lambda _, data: hits.extend(data))
                    worker.page_issue_signal.connect(lambda _, data: issues.extend(data))
                    worker.error_signal.connect(issues.append)
                    worker.run()
                    self.assertFalse(issues)
                    self.assertEqual(len(hits), count*2)
                    if hits:
                        self.assertEqual({h["status"] for h in hits}, {"suggested"})
