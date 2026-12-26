# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Metamorphic checks: adding a rule never uncovers an existing character."""
from itertools import permutations
import unittest

import fitz
from PyQt6.QtCore import QRectF
from docx import Document

from privacyguard.utils.helpers_pdf import deduplicate_rects, effective_pdf_export_masks
from privacyguard.utils.helpers_word_rules import merge_word_matches_with_priority, apply_word_rules_to_text
from privacyguard.utils.helpers_bookmark import redact_toc_titles
from privacyguard.utils.word_parts import map_word_content
from privacyguard.utils.literal_keywords import compile_keyword_patterns, iter_keyword_matches
from privacyguard.utils.review_decisions import geometry, pdf_review_hits
from privacyguard.workers.ocr_worker import dedup_page_rects, OCRWorker
from privacyguard.report import summarize_page_data


class ProtectionUnion(unittest.TestCase):
    def hit(self, start=0, end=70, name="自定义关键词", replacement="甲"):
        return dict(rect=QRectF(start, 20, end-start, 12), replace_text=replacement, rule=name)

    def test_coverage_is_monotonic_and_order_independent(self):
        hits = [self.hit(), self.hit(0, 110, "手机号码", ""), self.hit(90, 150)]
        for order in permutations(hits):
            reduced = deduplicate_rects(dedup_page_rects(list(order)))
            for i in range(150):
                self.assertTrue(any(h["rect"].contains(i + .5, 25) for h in reduced))
            self.assertEqual(len([h for h in reduced if h["replace_text"]]), 1)

    def test_keywords_union_crossing_and_adjacent_stays_separate(self):
        patterns = compile_keyword_patterns(["甲乙丙", "乙丙丁戊", "己"])
        spans = list(iter_keyword_matches("甲乙丙丁戊己", patterns))
        self.assertEqual([(a, b) for a,b,k in spans], [(0,5), (5,6)])
        rules = [dict(find=t, replace="X", enabled=True, mode="exact") for t, _ in patterns]
        self.assertEqual(apply_word_rules_to_text("甲乙丙丁戊己", rules), "XX")
        self.assertEqual(redact_toc_titles([[1, "甲乙丙丁戊己", 1]], rules), [[1, "XX", 1]])

    def test_word_phone_and_prefix_cover_all_eleven_digits(self):
        text = "13800001234后"
        for short, long in permutations([(0,7), (0,11)]):
            found = merge_word_matches_with_priority(text, [], "*",
                manual_matches=[dict(start=short[0], end=short[1], replacement="甲")],
                ocr_matches=[dict(start=long[0], end=long[1], replacement="乙")])
            self.assertEqual(len(found), 1)
            self.assertEqual((found[0]["start"],found[0]["end"], found[0]["text"]), (0,11,text[:11]))
            self.assertEqual(found[0]["replacement"],"甲")

    def test_word_direct_write_does_not_silently_drop_a_tail(self):
        doc = Document()
        doc.add_paragraph("甲乙丙丁戊")
        block = next(b for b in map_word_content(doc).blocks if b.text == "甲乙丙丁戊")
        block.replace([dict(start=0, end=3, replacement="X"), dict(start=1, end=5, replacement="X")])
        self.assertEqual(block.text, "X")

    def test_global_lookup_and_automatic_overlap_have_one_report_entry(self):
        entry = {0: {"ocr": [self.hit(0,110,"手机号码","")], "manual": [self.hit()]}}
        result = effective_pdf_export_masks(entry)[0]
        self.assertEqual(len(result["manual"]+result["ocr"]), 1)
        self.assertEqual(result["manual"][0]["rect"].right(),110)
        self.assertEqual(summarize_page_data(entry)[0],1)

    def test_different_rule_and_replacement_invalidates_exclusion(self):
        for changed in [self.hit(replacement="乙"), self.hit(name="其他规则")]:
            prior = self.hit()
            row = dict(geometry=geometry(prior), fingerprint="page", state="excluded",
                       replace_text="甲", rule=prior["rule"])
            e = {"_review":[row]}
            self.assertEqual(pdf_review_hits(e,[prior],"page"),[])
            self.assertEqual(pdf_review_hits(e,[changed],"page"),[changed])
            self.assertTrue(row["stale"])

    def test_only_custom_keywords_reported_as_custom(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((50, 30), "13800001234")
            worker = OCRWorker("", [], False, "13800001234", 1, 0, 0,
                               rule_name_pairs=[("手机号码", r"\d{11}")], pdf_bytes=doc.tobytes())
            hits = []
            worker.page_result_signal.connect(lambda page, rows: hits.extend(rows))
            worker.run()
            self.assertEqual(hits[0]["rule"], "自定义关键词")
