# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Two-pass OCR wrap matching. These fixtures are fully synthetic."""

import unittest
from unittest.mock import Mock, patch

import cv2
import fitz

from privacyguard.ocr.line_wrap import WrapMatcher
from privacyguard.ocr.mixed_pdf import iter_ocr_records
from privacyguard.ocr.scan_lines import row_bands, short_glyph_edges
from privacyguard.ocr.wrapped_search import line_part
from privacyguard.utils.literal_keywords import compile_keyword_patterns
from privacyguard.workers.ocr_worker import OCRWorker
from privacyguard.workers.search_worker import DocSearchWorker
from tests.unit.test_dense_scan import form, UPPER, OTHER, EXTRA


class ShortRowsTest(unittest.TestCase):
    def setUp(self):
        self.matcher = WrapMatcher(compile_keyword_patterns(["提交", "刘德华"]))
        self.image, self.records = form([UPPER, "交", OTHER, EXTRA])

    def hits(self, retry=True, locate=line_part):
        bands = row_bands(self.image, self.records) if retry else None
        return self.matcher.image(
            list(iter_ocr_records(self.records)),
            (0, 0, 148, len(self.image)),
            1,
            locate,
            image=self.image,
            bands=bands,
        )

    def test_short_final_lines_and_name(self):
        for text, term in [("交", "提交"), ("交。", "提交"), ("交材料。", "提交"), ("华", "刘德华")]:
            for pitch in (14, 18, 20):
                with self.subTest(text=text, pitch=pitch):
                    upper = UPPER if term == "提交" else UPPER[:-2] + "刘德"
                    self.image, self.records = form([upper, text, OTHER, EXTRA], pitch=pitch)
                    self.assertFalse(self.hits(False))
                    (found,) = self.hits()
                    self.assertEqual(found.term, term)
                    self.assertGreater(found.parts[0].x0, 100)
                    self.assertLess(found.parts[1].x1, 32)
                    self.assertLess(found.parts[0].y1, found.parts[1].y0)
                    masks = found.masks({term: "甲"})
                    self.assertEqual(sum(m["replace_text"] == "甲" for m in masks), 1)
                    self.assertTrue(all(m["status"] == "suggested" for m in masks))

    def test_primary_geometry_unchanged_no_duplicate(self):
        self.image, self.records = form([UPPER, "交", OTHER, EXTRA], pitch=23)
        (original,) = self.hits(False)

        def locate(row, start, end):
            self.assertFalse(row.ink_box)
            return line_part(row, start, end)

        (actual,) = self.hits(locate=locate)
        self.assertEqual(original.parts, actual.parts)

    def test_low_confidence_vetoes_retry_at_either_end(self):
        for i in (0, 1):
            self.records[i].confidence = 0.79
            self.assertFalse(self.hits())
            self.records[i].confidence = 0.97
        self.assertTrue(self.hits())

    def test_no_links_across_gutter_ruling_or_occupied_row(self):
        self.image[25:26, :, :] = 0
        self.assertFalse(self.hits())
        self.image, self.records = form([UPPER, "交", OTHER, EXTRA])
        self.image[:24, 55:88] = 255
        self.assertFalse(self.hits())
        self.image, self.records = form([UPPER, "另", "交", EXTRA])
        self.assertFalse(self.hits())
        self.image, self.records = form([UPPER, "交", OTHER, EXTRA])
        self.image[26:38, 76:93] = self.image[26:38, 13:30]
        self.image[26:38, 13:30] = 255
        self.records[1].box = [[x + 63, y] for x, y in self.records[1].box]
        self.assertFalse(self.hits())

    def test_single_glyph_with_disconnected_strokes(self):
        self.image[29:30, 13:30] = 255
        self.assertEqual(row_bands(self.image, self.records)[1], (26, 38))
        self.assertEqual(len(self.hits()), 1)

    def test_tiny_glyph_edges_require_faint_ink_outside_the_cut(self):
        image = self.image.copy()
        image[:] = 255
        box = (20, 28, 37, 40)
        self.assertEqual(short_glyph_edges(image, box, whole=True), box)
        image[32, 19] = 235
        image[27, 31] = 205
        image[40, 24] = 210
        self.assertEqual(short_glyph_edges(image, box, whole=True), (19, 27, 37, 41))
        self.assertEqual(short_glyph_edges(image, box, whole=False), (19, 28, 37, 40))
        image[32, 19] = 0
        self.assertEqual(short_glyph_edges(image, box, whole=False), box)

    def test_search_reuse_after_different_term_and_both_scan_paths(self):
        # Check cache independence from the first term. Use a nonzero clip origin.
        with fitz.open() as doc:
            page = doc.new_page(width=160, height=140)
            page.insert_text((10, 20), "Example")
            page.insert_image(
                fitz.Rect(19, 35, 93, 75), stream=cv2.imencode(".png", self.image)[1].tobytes()
            )
            buf = doc.tobytes()
        engine = Mock()
        engine.recognize.return_value = self.records
        engine.is_available.return_value = True
        cache = {}
        with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=engine):
            for term in ("无关", "提交", "提交"):
                search = DocSearchWorker(buf, term, cache)
                hits = []
                search.hit_signal.connect(lambda *a: hits.append(a[-1]))
                search.run()
                wrapped = [x for x in hits if len(x) == 2]
                if term == "无关":
                    self.assertFalse(hits)
                    continue
                self.assertEqual(len(wrapped), 1)
                self.assertEqual(wrapped[0][1], (25.5, 48, 8.5, 6))
            self.assertEqual(engine.recognize.call_count, 1)
            for targeted in (False, True):
                scan = OCRWorker(
                    "",
                    [],
                    False,
                    "",
                    2,
                    0,
                    0,
                    pdf_bytes=buf,
                    custom_keyword_rules=[{"find": "提交", "replace": "甲"}],
                    rule_name_pairs=[("全文查找", ".")] if targeted else [],
                )
                results = []
                scan.page_result_signal.connect(lambda _, items: results.extend(items))
                scan.run()
                parts = [r for r in results if r.get("status") == "suggested"]
                self.assertEqual(len(parts), 2)
                self.assertEqual(sum(r["replace_text"] == "甲" for r in parts), 1)
                self.assertEqual(parts[1]["rect"].getRect(), (25.5, 48, 8.5, 6))
