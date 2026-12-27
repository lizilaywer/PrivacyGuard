# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic Han stroke rows only. No documents, OCR models or user settings needed."""

import unittest
from unittest.mock import Mock, patch

import cv2
import fitz

from privacyguard.ocr.line_wrap import WrapMatcher, image_dividers, retain_original_wraps
from privacyguard.ocr.mixed_pdf import iter_ocr_records
from privacyguard.ocr.scan_lines import recover_rows, row_bands
from privacyguard.ocr.wrapped_search import line_part
from privacyguard.utils.literal_keywords import compile_keyword_patterns
from privacyguard.workers.ocr_worker import OCRWorker
from privacyguard.workers.search_worker import DocSearchWorker
from tests.unit.test_dense_scan import EXTRA, UPPER, form


class CompactScanTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.engine.recognize_lines.side_effect = lambda crops: [("", .1)] * len(crops)
        self.engine.is_available.return_value = True
        self.matcher = WrapMatcher(compile_keyword_patterns(["提交"]))

    def rows(self, pitch=14, line=None):
        image, records = form([EXTRA, UPPER, "交", EXTRA], pitch=pitch)
        for i, r in enumerate(records):
            y = 12 + pitch*i
            right = 16 + 14*len(r.text)
            r.box = [[14, y-2], [right, y-2], [right, y+14], [14, y+14]]
        if line == "horizontal":
            image[11+pitch*2] = 0
        if line == "vertical":
            image[11+pitch:17+2*pitch, 70] = 0
        if line == "red":
            image[11+pitch:17+2*pitch, 70] = (0, 0, 120)
        if line == "dot":
            image[11+pitch*2:15+pitch*2, 70] = 15
        return image, records

    def matches(self, image, records):
        measured = recover_rows(image, records, self.engine, lambda: False)
        prior = getattr(measured, "original", ())
        clip = (0, 0, image.shape[1], image.shape[0])
        bands = row_bands(image, measured)
        dividers = image_dividers(image, clip, 1, bands=bands)

        def check(rows, evidence):
            return self.matcher.image(list(iter_ocr_records(rows)), clip, 1, line_part,
                                      dividers=dividers, bands=evidence)

        return retain_original_wraps(check(measured, bands), check(prior, None)), bands

    def test_real_gap_below_full_height_character_stroke(self):
        matches, bands = self.matches(*self.rows())
        self.assertNotIn(1, bands)
        self.assertEqual(bands.paired[1][:2], (26, 38))
        self.assertEqual(bands.paired[2][:2], (40, 52))
        (found,) = matches
        self.assertEqual((found.parts[0].y1, found.parts[1].y0), (38, 40))
        self.assertEqual({h["status"] for h in found.masks({})}, {"suggested"})

    def test_overlap_needs_clear_gap_and_high_confidence(self):
        image, records = self.rows()
        records[2].confidence = .94
        self.assertFalse(self.matches(image, records)[0])
        records[2].confidence = .99
        image[38:40, 65:67] = 0
        self.assertFalse(self.matches(image, records)[0])

    def test_solid_ruling_blocks_both_layouts(self):
        for pitch in (14, 17):
            for rule in ("vertical", "horizontal"):
                with self.subTest(rule=rule, pitch=pitch):
                    matches, bands = self.matches(*self.rows(pitch, rule))
                    self.assertFalse(matches)
                    if rule == "vertical":
                        self.assertTrue(bands.rulings)

    def test_vertical_strokes_dot_and_warm_color_keep_existing_hit(self):
        for mark in (None, "dot", "red"):
            with self.subTest(mark=mark):
                matches, bands = self.matches(*self.rows(17, mark))
                self.assertEqual(len(matches), 1)
                self.assertFalse(bands.rulings)

    def test_first_column_border_needs_a_long_neutral_stroke(self):
        for length, color, blocked in ((23, 0, True), (14, 0, False), (23, (0, 0, 120), False)):
            with self.subTest(length=length, color=color):
                image, records = self.rows(17)
                image[28:28+length, 30] = color
                matches, bands = self.matches(image, records)
                self.assertEqual(bool(bands.rulings), blocked)
                self.assertEqual(len(matches), int(not blocked))

    def test_search_and_scan_share_offset_evidence_without_duplicate_hits(self):
        for pitch, rule, count in ((14, None, 1), (17, "vertical", 0), (14, "horizontal", 0)):
            image, records = self.rows(pitch, rule)
            with fitz.open() as doc:
                page = doc.new_page(width=160, height=140)
                page.insert_text((10, 20), "Example")
                area = fitz.Rect(19, 35, 19+image.shape[1]/2, 35+image.shape[0]/2)
                page.insert_image(area, stream=cv2.imencode(".png", image)[1].tobytes())
                buf = doc.tobytes()
            self.engine.recognize.return_value = records
            cache = {}
            with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=self.engine):
                self.engine.reset_mock()
                for word in ("无关词", "提交", "提交"):
                    search = DocSearchWorker(buf, word, cache)
                    hits, errors = [], []
                    search.hit_signal.connect(lambda *args: hits.append(args[-1]))
                    search.error_signal.connect(errors.append)
                    search.run()
                    self.assertFalse(errors)
                    self.assertEqual(len(hits), count if word == "提交" else 0)
                    if hits:
                        self.assertEqual(hits[0][1][1], 55)
                self.assertEqual(self.engine.recognize.call_count, 1)
                for targeted in (False, True):
                    worker = OCRWorker(
                        "", [], False, "", 2, 0, 0, pdf_bytes=buf,
                        custom_keyword_rules=[{"find": "提交", "replace": "甲"}],
                        rule_name_pairs=[("全文查找", ".")] if targeted else [])
                    hits = []
                    worker.page_result_signal.connect(lambda _, data: hits.extend(data))
                    worker.page_issue_signal.connect(lambda _, issues: errors.extend(issues))
                    worker.error_signal.connect(errors.append)
                    worker.run()
                    self.assertFalse(errors)
                    self.assertEqual(len(hits), 2*count)
                    self.assertEqual(sum(h["replace_text"] == "甲" for h in hits), count)
                    if hits:
                        self.assertEqual(hits[1]["rect"].top(), 55)
                        self.assertEqual({h["status"] for h in hits}, {"suggested"})
