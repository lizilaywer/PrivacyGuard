# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Offline cross-line positioning, workflow and review regression tests."""
import unittest
from itertools import product

import fitz

from privacyguard.ocr.line_wrap import WrapMatcher
from privacyguard.ocr.person_name import build_person_name_pattern
from privacyguard.ocr.wrapped_search import cached_wraps
from privacyguard.report import summarize_page_data
from privacyguard.utils.helpers_pdf import snapshot_page_data, restore_page_data
from privacyguard.utils.literal_keywords import compile_keyword_patterns
from privacyguard.utils.review_decisions import (
    apply_scan_groups, decide_pdf_group, page_fingerprint, pdf_review_rows, pending_message)
from privacyguard.workers.search_worker import DocSearchWorker
from privacyguard.workers.ocr_worker import OCRWorker


def create_page(left="刘德", right="华，出席。", angle=0, indent=0, other=0,
                barrier="", distance=20, shift=0):
    doc = fitz.open()
    p = doc.new_page(width=410, height=180)
    x = 220 if other == 2 else 20
    width = 15 if other else 30

    def put(x, y, text):
        p.insert_text((x, y), text, fontname="china-s", fontsize=12)

    put(x, 30, "各"*width)
    put(x+indent*12, 50, "据"*(width-2-len(left)-indent)+"原告"+left)
    if barrier == "line":
        p.draw_line((x, 59), (x+width*12, 59))
    if barrier == "cell":
        p.draw_rect((x-1, 38, x+width*12, 59))
    if barrier == "page":
        p.set_rotation(angle)
        p = doc.new_page(width=410, height=180)
    put(x+shift, 50+distance, right)
    if other:
        for y in (30, 50, 70, 90):
            put(20 if other == 2 else 220, y, "同页刘德凯和中华路保留")
    p.set_rotation(angle)
    return doc


def scan_doc(doc, *, name=False, keyword="刘德华", replacement="甲"):
    w = OCRWorker("", [build_person_name_pattern()] if name else [], False, "", 2, 0, 0,
                  pdf_bytes=doc.tobytes(), custom_keyword_rules=[] if name else [
                      {"find": keyword, "replace": replacement}])
    found, done = {}, []
    w.page_result_signal.connect(lambda p, hits: found.__setitem__(p, hits))
    w.finished_signal.connect(done.append)
    w.run()
    assert not done[-1]["__scan_meta__"]["issues"], done
    return found


class TestWrapping(unittest.TestCase):
    def setUp(self):
        self.wrap = WrapMatcher(compile_keyword_patterns(["刘德华"]))

    def test_two_distinct_parts_in_either_column_and_each_rotation(self):
        for angle, indent, col, i in product((0, 90, 180, 270), (0, 2), (0, 1, 2), (1, 2)):
            with self.subTest(case=(angle, indent, col, i)), create_page(
                    "刘德华"[:i], "刘德华"[i:], angle, indent, col) as d:
                page = d[0]
                hit, = self.wrap.pdf(page)
                first, second = [r * page.derotation_matrix for r in hit.parts]
                self.assertAlmostEqual(first.width, 12*i, places=2)
                self.assertAlmostEqual(second.width, 12*(3-i), places=2)
                self.assertLess(first.y1, second.y0)
                self.assertAlmostEqual(second.x0, 220 if col == 2 else 20, places=2)
                self.assertNotIn("可能", hit.hint)

    def test_never_bridge_non_neighbors(self):
        for kwargs in [dict(barrier="line"), dict(barrier="cell"), dict(barrier="page"),
                       dict(left="刘德。"), dict(distance=48), dict(shift=200), dict(shift=24)]:
            with self.subTest(kwargs=kwargs), create_page(**kwargs) as doc:
                self.assertFalse(any(self.wrap.pdf(page) for page in doc))

    def test_person_title_does_not_teach_incomplete_name_to_other_pages(self):
        for suffix in ("华", "华，到庭", "华南分区"):
            with self.subTest(suffix=suffix), create_page(right=suffix, other=1) as doc:
                doc.new_page().insert_text((20, 50), "刘德凯和刘德明均在场", fontname="china-s")
                found = scan_doc(doc, name=True)
                self.assertEqual(len(found[0]), 2)
                self.assertEqual(found[1], [])
                self.assertTrue(all(r["status"] == "suggested" for r in found[0]))
                if suffix.startswith("华南"):
                    self.assertIn("可能", found[0][0]["review_hint"])

    def test_related_occurrences_do_not_auto_redact(self):
        with create_page() as doc:
            doc.new_page().insert_text((20, 50), "另有刘德华。", fontname="china-s")
            found = scan_doc(doc, name=True)
            self.assertEqual(len(found[1]), 1)
            self.assertEqual(found[1][0]["status"], "suggested")

    def test_only_confirmed_parts_become_one_protection(self):
        with create_page(left="刘", right="德华") as d:
            entry = {"ocr": [], "manual": []}
            hits = scan_doc(d)[0]
            page = d[0]
            apply_scan_groups(entry, hits)
            data = {0: entry}
            self.assertEqual(summarize_page_data(data)[0], 0)
            self.assertTrue(pending_message(data))
            snap = snapshot_page_data(data)
            self.assertNotIn("刘德华", str(snap))
            self.assertEqual(snapshot_page_data(restore_page_data(snap)), snap)
            row, = pdf_review_rows(0, entry)
            fingerprint = page_fingerprint(page)
            self.assertTrue(decide_pdf_group(entry, row, "confirmed", fingerprint))
            self.assertEqual(summarize_page_data(data)[0], 1)
            self.assertEqual([h["replace_text"] for h in entry["ocr"]], ["甲", ""])
            self.assertFalse(pending_message(data))
            apply_scan_groups(entry, hits, page)
            self.assertEqual(len(entry["ocr"]), 2)
            row, = pdf_review_rows(0, entry)
            self.assertEqual(row["state"], "confirmed")
            self.assertTrue(decide_pdf_group(entry, row, "excluded", fingerprint))
            apply_scan_groups(entry, hits, page)
            self.assertFalse(entry["ocr"] or entry["_pending"])
            row, = pdf_review_rows(0, entry)
            self.assertTrue(decide_pdf_group(entry, row, "restore", fingerprint))
            self.assertEqual(len(entry["ocr"]), 2)
            new = scan_doc(d, replacement="新")[0]
            apply_scan_groups(entry, new, page)
            self.assertFalse(entry["ocr"])
            self.assertEqual(len(entry["_pending"]), 2)

    def test_targeted_choice_survives_regular_scan(self):
        with create_page() as d:
            hit, = self.wrap.pdf(d[0])
            entry = {"manual": [], "ocr": []}
            items = hit.masks({"刘德华": "甲"}, "全文查找")
            apply_scan_groups(entry, items, targeted=True)
            apply_scan_groups(entry, [])
            row, = pdf_review_rows(0, entry)
            self.assertTrue(decide_pdf_group(entry, row, "confirmed", page_fingerprint(d[0])))
            apply_scan_groups(entry, [], d[0])
            self.assertEqual(len(entry["manual"]), 2)
            self.assertEqual(entry["ocr"], [])

    def test_search_uses_same_two_rectangles(self):
        for first, second, target in [("刘德", "华", "刘德华"), ("1380000", "1234", "13800001234")]:
            for normalized, barrier in product((False, True), ("", "cell")):
                with self.subTest(normalize=normalized, barrier=barrier), create_page(
                        first, second, angle=90, barrier=barrier) as d:
                    w = DocSearchWorker(d.tobytes(), target, {}, normalize=normalized)
                    found, done = [], []
                    w.hit_signal.connect(lambda *args: found.append(args))
                    w.finished_signal.connect(done.append)
                    w.run()
                    self.assertEqual(done, [0 if barrier else 1])
                    if found:
                        self.assertEqual(len(found[0][-1]), 2)

    def test_ocr_cache_does_not_join_different_images_or_grid_cells(self):
        clip = (10, 0, 120, 50)
        record = {"text": "原告刘德\n华", "spans": [(0, 4, (10, 5, 45, 12)), (5, 6, (10, 24, 12, 12))]}
        self.assertEqual(cached_wraps(self.wrap,record), [])
        record["regions"] = [(clip, ()), ((10, 23, 120, 50), ())]
        self.assertEqual(cached_wraps(self.wrap,record), [])
        record["regions"] = [(clip, ((20, 10, 110),))]*2
        self.assertEqual(cached_wraps(self.wrap,record), [])
        record["regions"] = [(clip, ())]*2
        self.assertEqual(len(cached_wraps(self.wrap,record)), 1)
