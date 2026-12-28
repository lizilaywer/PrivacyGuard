# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

import unittest

from PyQt6.QtCore import QRectF

from privacyguard.utils.helpers_pdf import restore_page_data, snapshot_page_data, effective_pdf_export_masks
from privacyguard.utils.pdf_hits import grouped_parts, hit_groups, token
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

    def test_latest_pending_replacement_after_draft_and_rescan(self):
        for targeted, deep in ((True, False), (True, True), (False, True)):
            for multi in (True, False):
                for replacement in ("乙", ""):
                    with self.subTest(targeted=targeted, deep=deep, multi=multi, replacement=replacement):
                        entry = {"manual": [], "ocr": []}
                        old = proposal(90, targeted=targeted, multi=multi)
                        for hit in old:
                            hit["kind"] = "deep" if deep else "quick"
                        apply_scan_groups(entry, old, targeted=targeted)
                        entry = restore_page_data(snapshot_page_data({0: entry}))[0]
                        previous = next(pdf_review_rows(0, entry))
                        newer = [dict(h, group="wm-new", kind="quick",
                                      replace_text=replacement if h["replace_text"] else "") for h in old]
                        apply_scan_groups(entry, newer, targeted=targeted)
                        self.assertEqual(entry["_pending"], newer)
                        self.assertEqual(entry["manual"] + entry["ocr"], [])
                        self.assertFalse(decide_pdf_group(entry, previous, "confirmed", "a"))
                        row = next(pdf_review_rows(0, entry))
                        self.assertNotEqual(previous["choice_key"], row["choice_key"])
                        self.assertTrue(decide_pdf_group(entry, row, "confirmed", "a"))
                        exported = effective_pdf_export_masks({0: entry})[0]["manual"]
                        self.assertEqual(len(exported), len(old))
                        self.assertEqual([h["replace_text"] for h in exported if h["replace_text"]],
                                         [replacement] if replacement else [])

    def test_previous_deep_read_absent_from_current_pass(self):
        for targeted in (True, False):
            old = [dict(h, kind="deep", rule_id=token(("材料",)), rule="全文查找" if targeted else "自定义关键词")
                   for h in proposal(90, targeted=targeted, multi=True)]
            entry = {"manual": [], "ocr": [], "_pending": old.copy()}
            for scope, term in ((not targeted, "材料"), (targeted, "另一词")):
                self.assertEqual(append_proposals(entry, [], "a", keyword_replacements={term: "乙"},
                                                  targeted=scope), 0)
                self.assertEqual(entry["_pending"], old)
            apply_scan_groups(entry, [], targeted=targeted, keyword_replacements={"材料": "乙"})
            self.assertEqual([h["replace_text"] for h in entry["_pending"]], ["乙", ""])
            self.assertEqual(append_proposals(entry, [], "a", keyword_replacements={"材料": ""},
                                              targeted=targeted), 1)
            self.assertEqual([h["replace_text"] for h in entry["_pending"]], ["", ""])
            self.assertEqual(entry["manual"] + entry["ocr"], [])

    def test_page_refresh_respects_existing_decisions_and_distinct_rules(self):
        old = proposal(90, targeted=True)
        newer = [dict(old[0], group="wm-new", replace_text="乙")]
        for changes in ({"action": "scan"}, {"rule_id": "other"}, {"reading_turn": 90},
                        {"rect": QRectF(92, 8, 40, 20)}):
            entry = {"manual": [], "ocr": [], "_pending": old.copy()}
            self.assertEqual(append_proposals(entry, [dict(newer[0], **changes)], "a"), 0)
            self.assertEqual(entry["_pending"], old)
        entry = {"manual": [], "ocr": [], "_pending": newer.copy()}
        self.assertTrue(decide_pdf_group(entry, next(pdf_review_rows(0, entry)), "excluded", "a"))
        self.assertEqual(append_proposals(entry, old, "a"), 1)
        self.assertEqual(append_proposals(entry, newer, "a"), 0)
        self.assertEqual(entry["_pending"], old)
        self.assertEqual(append_proposals(entry, newer, "b"), 1)
        self.assertEqual(append_proposals(entry, newer, "b"), 0)
        row = next(r for r in pdf_review_rows(0, entry) if r["source"] == "_pending")
        self.assertTrue(decide_pdf_group(entry, row, "confirmed", "b"))
        self.assertEqual(append_proposals(entry, old, "b"), 0)
        self.assertEqual(entry["manual"][0]["replace_text"], "乙")
        self.assertEqual(entry["_pending"], [])

    def test_restored_reread_needs_preview_again(self):
        for targeted in (True, False):
            entry = {"manual": [], "ocr": []}
            original = [dict(h, kind="deep") for h in proposal(90, targeted=targeted, multi=True)]
            self.assertEqual(append_proposals(entry, original, "a"), 1)
            self.assertTrue(decide_pdf_group(entry, next(pdf_review_rows(0, entry)), "excluded", "a"))
            entry = restore_page_data(snapshot_page_data({0: entry}))[0]
            excluded = next(pdf_review_rows(0, entry))
            self.assertTrue(excluded["watermark"])
            self.assertFalse(decide_pdf_group(entry, excluded, "restore", "b"))
            self.assertTrue(decide_pdf_group(entry, excluded, "restore", "a"))
            self.assertEqual(entry["_pending"], original)
            pending = next(pdf_review_rows(0, entry))
            self.assertTrue(pending["watermark"])
            self.assertEqual(pending["source"], "_pending")
            self.assertEqual(entry["manual"] + entry["ocr"] + entry["_review"], [])
            self.assertTrue(decide_pdf_group(entry, pending, "excluded", "a"))
            entry["manual"].extend(h["rect"] for h in original)
            self.assertFalse(decide_pdf_group(entry, excluded, "restore", "a"))
            self.assertEqual(entry["_pending"], [])

    def test_restore_ordinary_ocr_still_applies_immediately(self):
        row = next(pdf_review_rows(0, self.entry))
        self.assertTrue(decide_pdf_group(self.entry, row, "excluded", "a"))
        row = next(pdf_review_rows(0, self.entry))
        self.assertTrue(decide_pdf_group(self.entry, row, "restore", "a"))
        self.assertEqual(len(self.entry["ocr"]), 1)
        self.assertFalse(self.entry.get("_pending"))
