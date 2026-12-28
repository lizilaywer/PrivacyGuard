# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

import unittest

from PyQt6.QtCore import QRectF

from privacyguard.utils.helpers_pdf import restore_page_data, snapshot_page_data, effective_pdf_export_masks
from privacyguard.utils.pdf_hits import grouped_parts, hit_groups
from privacyguard.utils.review_decisions import apply_scan_groups, decide_pdf_group, pdf_review_rows
from privacyguard.utils.watermark_proposals import append_proposals, novel_groups


def proposal(x=24, *, multi=False, targeted=False):
    areas = [QRectF(x, 8, 40, 20)]
    if multi:
        areas.append(QRectF(3, 31, 20, 20))
    return grouped_parts(areas, "甲", f"wm-{x}-{multi}", rule="自定义关键词",
                         action="targeted" if targeted else "scan", rule_id="test",
                         origin="watermark", status="suggested", review_hint="水印补读")


class Proposals(unittest.TestCase):
    def setUp(self):
        self.primary = {"rect": QRectF(10, 8, 40, 20), "rule_id": "test", "replace_text": "甲"}
        self.entry = {"manual": [], "ocr": [self.primary]}

    def test_no_mutation_or_demotion(self):
        for x in [10, 13, 6]:
            self.assertEqual(append_proposals(self.entry, proposal(x), "a"), 0)
            self.assertEqual(novel_groups([self.primary], proposal(x)), [])
        self.assertEqual(self.entry, {"manual": [], "ocr": [self.primary]})
        self.assertEqual(self.primary["rect"], QRectF(10, 8, 40, 20))
        self.assertNotIn("status", self.primary)

    def test_new_groups_confirmation_and_roundtrip(self):
        for targeted in (False, True):
            entry = {"ocr": [self.primary], "manual": []}
            rows = proposal(123, multi=True, targeted=targeted)
            self.assertEqual(append_proposals(entry, rows, "a"), 1)
            self.assertEqual(append_proposals(entry, rows, "a"), 0)
            self.assertEqual(len(entry["_pending"]), 2)
            self.assertEqual(effective_pdf_export_masks({0: entry})[0]["ocr"], [self.primary])
            entry = restore_page_data(snapshot_page_data({0: entry}))[0]
            row = next(r for r in pdf_review_rows(0, entry) if r["source"] == "_pending")
            self.assertTrue(decide_pdf_group(entry, row, "confirmed", "a"))
            self.assertEqual(entry["_pending"], [])
            self.assertEqual(len(entry["manual"]), 2)
            self.assertEqual(sum(bool(r["replace_text"]) for r in entry["manual"]), 1)
            self.assertEqual(append_proposals(entry, rows, "a"), 0)

    def test_incomplete_group_not_appended(self):
        rows = proposal(110, multi=True)
        rows[1]["status"] = "confirmed"
        self.assertEqual(append_proposals(self.entry, rows, "a"), 0)
        self.assertNotIn("_pending", self.entry)

    def test_tall_skewed_primary_but_keep_adjacent_occurrence(self):
        self.primary["rect"] = QRectF(6, 0, 44, 46)
        self.assertFalse(novel_groups([self.primary], proposal(14)))
        self.assertEqual(novel_groups([self.primary], proposal(53)), proposal(53))
        self.assertEqual(self.primary["rect"], QRectF(6, 0, 44, 46))
        self.assertEqual(novel_groups([self.primary], [dict(proposal(53)[0], rect=None)]), [])

    def test_exclusion_scoped_to_revision(self):
        hits = proposal(110)
        append_proposals(self.entry, hits, "one")
        row = next(r for r in pdf_review_rows(0, self.entry) if r["source"] == "_pending")
        self.assertTrue(decide_pdf_group(self.entry, row, "excluded", "one"))
        self.assertEqual(append_proposals(self.entry, hits, "one"), 0)
        self.assertEqual(append_proposals(self.entry, hits, "two"), 1)

    def test_second_scan_prefers_new_primary_to_old_proposal(self):
        rows = proposal(95)
        rows[0]["kind"] = "deep"
        append_proposals(self.entry, rows, "one")
        first = dict(self.primary, rect=QRectF(77, 1, 41, 37))
        apply_scan_groups(self.entry, [first])
        self.assertEqual(self.entry["_pending"], [])
        self.assertEqual(self.entry["ocr"], [first])
        self.assertEqual(append_proposals(self.entry, proposal(119), "one"), 1)

    def test_grouped_when_first_part_near_prior(self):
        self.assertEqual(len(hit_groups(novel_groups([self.primary], proposal(10, multi=True)))), 1)

    def test_auto_keeps_initial_scan(self):
        entry = {"ocr": [], "manual": []}
        incoming = [self.primary] + proposal(13) + proposal(105)
        self.assertEqual(apply_scan_groups(entry, incoming), 1)
        self.assertEqual(len(entry["_pending"]), 1)
        self.assertEqual(entry["ocr"], [self.primary])
        self.assertIs(entry["ocr"][0], self.primary)
        self.assertEqual(entry["_pending"][0]["rect"].x(), 105)
