# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Collisions between complete names, partial masks and manual actions."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QRectF

from privacyguard.report import summarize_page_data
from privacyguard.utils.export_transaction import save_report_copy
from privacyguard.utils.helpers_pdf import snapshot_page_data, restore_page_data
from privacyguard.utils.pdf_hits import (
    add_targeted,
    grouped_parts,
    effective_entry,
    hit_groups,
    rect_of,
    remove_group,
    value,
)
from privacyguard.utils.review_decisions import (
    apply_scan_groups,
    conflict_message,
    decide_pdf_group,
    forget_removed_confirmations,
    pdf_review_hits,
    pdf_review_rows,
)


class GroupCollisions(unittest.TestCase):
    def setUp(self):
        self.first = QRectF(250, 15, 40, 20)
        self.end = QRectF(20, 45, 20, 20)
        self.phrase = grouped_parts(
            [self.first, self.end], "全", status="suggested", action="scan", rule="自定义关键词", rule_id="long"
        )
        self.short = dict(rect=self.first, replace_text="短", rule="自定义关键词", rule_id="short")
        self.tail = dict(rect=self.end, replace_text="尾")
        self.entry = {"ocr": [], "manual": []}

    def rows(self):
        return list(pdf_review_rows(0, self.entry))

    def decide(self, row, state):
        self.assertTrue(decide_pdf_group(self.entry, row, state, "page"))

    def test_fractional_target_restored_then_rescanned_stays_one_label(self):
        boxes = [QRectF(71.01234, 12.222217, 17.99178, 12.111113),
                 QRectF(10.055556, 34.711113, 12.311118, 12.131313)]
        hits = grouped_parts(boxes, "全", status="suggested", action="targeted", rule="全文查找")
        apply_scan_groups(self.entry, hits, targeted=True)
        for state in ("confirmed", "excluded", "restore"):
            self.decide(self.rows()[0], state)
        restored = [QRectF(rect_of(h)) for h in self.entry["manual"]]
        for _ in range(3):
            active = pdf_review_hits(self.entry, hits, "page", targeted=True)
            self.assertTrue(all(h["status"] == "confirmed" for h in active))
            self.assertEqual(add_targeted(self.entry, active), 0)
            group, = hit_groups(effective_entry(self.entry)["manual"])
            self.assertEqual([value(h, "replace_text") for h in group], ["全", ""])
            for hit, raw, saved in zip(group, boxes, restored):
                self.assertTrue(rect_of(hit).contains(raw))
                self.assertTrue(rect_of(hit).contains(saved))
        separate = [dict(h, rect=rect_of(h).translated(1, 0)) for h in hits]
        add_targeted(self.entry, separate)
        self.assertEqual(len(self.entry["manual"]), 4)

    def test_same_first_box_independent_decisions_are_order_independent(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.entry = {"ocr": [], "manual": []}
                hits = [self.short] + self.phrase
                apply_scan_groups(self.entry, hits)
                short, phrase = self.rows()
                for row in [short, phrase] if reverse else [phrase, short]:
                    self.decide(row, "excluded" if row is short else "confirmed")
                self.assertEqual(len(self.entry["_review"]), 2)
                self.entry = restore_page_data(snapshot_page_data({0: self.entry}))[0]
                filtered = pdf_review_hits(self.entry, hits, "page")
                self.assertEqual([h["status"] for h in filtered], ["confirmed", "confirmed"])
                self.assertFalse(any(d["stale"] for d in self.entry["_review"]))
                _, excluded = self.rows()
                self.decide(excluded, "restore")
                self.assertEqual(len(self.entry["ocr"]), 3)
                self.assertEqual(summarize_page_data({0: self.entry})[0], 1)

    def test_excluding_and_restoring_two_hits_with_the_same_first_rectangle(self):
        apply_scan_groups(self.entry, [self.short] + self.phrase)
        for row in self.rows():
            self.decide(row, "excluded")
        short, phrase = self.rows()
        self.assertFalse(decide_pdf_group(self.entry, {"geometry": short["geometry"]}, "restore", "page"))
        self.decide(phrase, "restore")
        self.assertEqual(len(self.entry["ocr"]), 2)
        self.decide(short, "restore")
        self.assertEqual(len(self.entry["ocr"]), 3)

    def test_three_competing_labels_cover_both_lines_only_once_and_dont_mutate(self):
        apply_scan_groups(self.entry, [self.short, self.tail] + self.phrase)
        self.decide(self.rows()[-1], "confirmed")
        before = snapshot_page_data({0: self.entry})
        visible = effective_entry(self.entry)
        self.assertEqual(effective_entry(visible), visible)
        self.assertEqual(snapshot_page_data({0: self.entry}), before)
        (group,) = hit_groups(visible["ocr"])
        self.assertEqual([value(h, "replace_text") for h in group], ["全", ""])
        self.assertEqual([rect_of(h) for h in group], [self.first, self.end])
        self.assertIn("1 处", conflict_message({0: visible}))
        self.assertNotIn("短", conflict_message({0: visible}))

    def test_connected_hits_preserve_neighbors_and_manual_veto(self):
        for label in ("", "手"):
            self.entry = {
                "manual": [dict(rect=QRectF(29, 45, 31, 20), replace_text=label)],
                "ocr": [dict(h, status="confirmed") for h in self.phrase]
                + [dict(rect=QRectF(60, 45, 40, 20), replace_text="另")],
            }
            visible = effective_entry(self.entry)
            self.assertEqual(len(visible["manual"]), 2)
            self.assertEqual(len(visible["ocr"]), 1)
            self.assertEqual(visible["ocr"][0]["replace_text"], "另")
            self.assertEqual("".join(value(h, "replace_text") for h in visible["manual"]), label)
            self.assertTrue(any(rect_of(h) == QRectF(20, 45, 40, 20) for h in visible["manual"]))
            self.assertTrue(any(rect_of(h) == self.first for h in visible["manual"]))
            self.assertFalse(any(rect_of(h).contains(120, 40) for h in visible["manual"]))

    def test_targeted_and_normal_pending_keep_distinct_provenance(self):
        tagged = [dict(h, action="targeted", rule="全文查找") for h in self.phrase]
        apply_scan_groups(self.entry, tagged, targeted=True)
        apply_scan_groups(self.entry, self.phrase)
        first, second = self.rows()
        self.assertEqual(len(first["parts"]), 2)
        self.decide(first, "confirmed")
        self.decide(second, "excluded")
        self.assertEqual(len(self.entry["manual"]), 2)
        self.assertEqual(pdf_review_hits(self.entry, self.phrase, "page"), [])
        reviewed = pdf_review_hits(self.entry, tagged, "page", targeted=True)
        self.assertTrue(all(h["status"] == "confirmed" for h in reviewed))
        self.assertEqual(len(reviewed), 2)

    def test_right_click_removal_does_not_reconfirm_on_a_rescan(self):
        apply_scan_groups(self.entry, self.phrase)
        self.decide(self.rows()[0], "confirmed")
        remove_group(self.entry["ocr"], 1)
        forget_removed_confirmations(self.entry)
        self.assertFalse(self.entry["ocr"])
        self.assertEqual(pdf_review_hits(self.entry, self.phrase, "page"), self.phrase)

    def test_report_save_leaves_existing_and_concurrently_created_files_intact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / "文件_脱敏报告.txt"
            original.write_bytes(b"previous")
            with ThreadPoolExecutor(4) as pool:
                paths = list(pool.map(lambda n: save_report_copy(root / "文件.pdf", str(n)), range(12)))
            self.assertEqual(len(set(paths)), 12)
            for i, path in enumerate(paths):
                self.assertEqual(path.read_text(encoding="utf8"), str(i))
            self.assertEqual(original.read_bytes(), b"previous")
