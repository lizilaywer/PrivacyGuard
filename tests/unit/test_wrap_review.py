# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Exercise multi-page keyword review without loading OCR models or private inputs."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz
from PyQt6.QtCore import QRectF
from PyQt6.QtWidgets import QDialog

from privacyguard.ui import wrap_review
from privacyguard.utils.pdf_hits import grouped_parts, token
from privacyguard.utils.review_decisions import apply_scan_groups, page_fingerprint, pending_count


def parts(y, word="提交", label="甲", **overrides):
    meta = dict(rule="全文查找", rule_id=token((word,)), action="targeted", status="suggested")
    meta.update(overrides)
    return grouped_parts([QRectF(140, y, 13, 12), QRectF(20, y+15, 13, 12)], label, **meta)


def entry(hits):
    return {"ocr": [], "manual": [], "_pending": hits}


class TestWrapReview(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open()
        self.addCleanup(self.doc.close)
        self.doc.new_page()
        self.doc.new_page()
        self.data = {i: entry(parts(30)) for i in (0, 1)}
        self.window = SimpleNamespace(
            doc=self.doc, page_data=self.data, _document_generation=10,
            btn_save=Mock(), _capture_undo_state=Mock(), render_view=Mock(), refresh_review=Mock(),
            show_pending_review=Mock(), _set_info_bar_message=Mock())

    def test_prompt_is_limited_to_new_complete_pairs(self):
        self.window.active_worker = SimpleNamespace()
        hits = parts(90)
        wrap_review.remember_batch(self.window, 0, hits)
        apply_scan_groups(self.data[0], hits, targeted=True)
        self.assertTrue(wrap_review.defer_scan_prompt(self.window))
        rows = self.window.active_worker._wrap_rows
        self.assertEqual([r["group"] for r in rows], [hits[0]["group"]])
        self.assertEqual(pending_count(self.data), 3)
        self.window._pending_error_msg = "failed"
        self.assertFalse(wrap_review.defer_scan_prompt(self.window))

    def test_same_keyword_and_replacement_only_two_visible(self):
        hits = (parts(10) + parts(50, "其他") + parts(90, label="乙")
                + parts(130, action="scan", rule="自定义关键词") + parts(170) + parts(210))
        rows = wrap_review.preview_rows({0: entry(hits)})
        self.assertEqual([r["parts"][0][1] for r in rows], [10, 170])

    def test_preset_conflict_and_damaged_groups_stay_individual(self):
        hits = (parts(10, conflict=True) + parts(50, rule="姓名", action="scan")
                + parts(90, rule_id="") + parts(130)[:1] + parts(170)[::-1])
        self.assertFalse(wrap_review.preview_rows({0: entry(hits)}))

    def test_apply_two_pages_in_one_undo_step(self):
        active = self.data[0]["manual"]
        self.data[1]["_pending"].extend(parts(120))
        rows = wrap_review.preview_rows(self.data)
        fp = {i: page_fingerprint(self.doc[i]) for i in self.data}
        self.assertTrue(wrap_review._commit(self.window, rows, deepcopy(self.data), fp))
        self.assertIs(active, self.data[0]["manual"])
        for page in self.data.values():
            self.assertEqual(len(page["manual"]), 2)
            self.assertEqual("".join(h["replace_text"] for h in page["manual"]), "甲")
        self.assertEqual(wrap_review.count_applied(self.data), 2)
        self.assertEqual(pending_count(self.data), 1)
        self.window._capture_undo_state.assert_called_once_with()

    def test_mismatched_second_page_never_commits_first(self):
        rows = wrap_review.preview_rows(self.data)
        before = deepcopy(self.data)
        fp = {i: page_fingerprint(self.doc[i]) for i in self.data}
        self.doc[1].insert_text((50, 50), "changed")
        self.assertFalse(wrap_review._commit(self.window, rows, before, fp))
        self.assertEqual(before, self.data)
        fp[1] = page_fingerprint(self.doc[1])
        rows[1]["group"] = "changed"
        self.assertFalse(wrap_review._commit(self.window, rows, before, fp))
        self.assertEqual(before, self.data)
        self.window._capture_undo_state.assert_not_called()

    def test_changed_document_during_preview_rejects_confirmation(self):
        def replace_document():
            self.window._document_generation += 1
            return QDialog.DialogCode.Accepted

        with (patch.object(wrap_review, "review_preview"),
              patch.object(wrap_review, "WrapReviewDialog") as dialog):
            dialog.return_value.exec.side_effect = replace_document
            wrap_review.offer(self.window)
            dialog.return_value.exec.assert_called_once()
        self.assertEqual(pending_count(self.data), 2)
        self.window._capture_undo_state.assert_not_called()

    def test_incomplete_preview_cannot_be_confirmed(self):
        pair = [(50, 20, 10, 10), (-2, 35, 10, 10)]
        self.assertIsNone(wrap_review.review_preview(self.doc[0], pair, 218, require_all=True))

    def test_coverage_distinguishes_targeted_from_full_scan(self):
        self.assertIn("已按指定文字查找", wrap_review.coverage(self.data, 0))
        self.assertNotIn("0/", wrap_review.coverage(self.data, 0))
        self.assertIn("1/2", wrap_review.coverage(self.data, 1))
        self.assertIn("全文查找未完成", wrap_review.coverage(self.data, 2, True))
