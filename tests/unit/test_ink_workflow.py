# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Protect independent review decisions and propagate partial checks."""
from itertools import permutations
from unittest import TestCase
from unittest.mock import Mock, patch

import cv2
import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.helpers_pdf import deduplicate_rects, restore_page_data, snapshot_page_data
from privacyguard.utils.pdf_hits import effective_entry, grouped_parts
from privacyguard.utils.review_decisions import (
    apply_scan_groups, decide_pdf_group, pdf_review_rows, pending_message,
)
from privacyguard.utils.scan_state import incomplete_message
from privacyguard.workers.ocr_worker import OCRWorker, dedup_page_rects


def sample():
    with fitz.open() as doc:
        p = doc.new_page(width=330, height=240)
        p.insert_text((108, 134), "ALPHA")
        p.draw_circle((130, 125), 43, color=(.85, 0, 0), width=3)
        return doc.tobytes()


def run_check(rules, engine):
    worker = OCRWorker("", rules, False, "ALPHA", 1.5, 0, 0,
                       seal_detection_enabled=True, signature_detection_enabled=True,
                       pdf_bytes=sample())
    pages, result, issues = {}, {}, {}
    worker.page_result_signal.connect(pages.__setitem__)
    worker.page_issue_signal.connect(issues.__setitem__)
    worker.finished_signal.connect(result.update)
    with patch.object(worker, "_get_engine", return_value=engine):
        worker.run()
    return pages[0], result, issues


class IndependentGraphics(TestCase):
    def setUp(self):
        self.word = dict(rect=QRectF(5, 8, 20, 11), rule="自定义关键词", replace_text="甲")
        self.seal = dict(rect=QRectF(1, 1, 35, 35), rule="印章", replace_text="")
        self.print = dict(self.seal, rule="签名手印")

    def test_each_rule_can_be_excluded_alone_and_restored(self):
        for order in permutations([self.word, self.seal, self.print]):
            hits = deduplicate_rects(dedup_page_rects(list(order) * 2))
            self.assertEqual(len(hits), 3)
            entry = dict(ocr=hits, manual=[])
            visible = effective_entry(entry)["ocr"]
            self.assertEqual(len(visible), 2)
            self.assertIn(self.seal["rect"], [h["rect"] for h in visible])
            self.assertEqual([h for h in visible if h["replace_text"]], [self.word])
            self.assertFalse(any(h.get("conflict") for h in visible))
            row = next(pdf_review_rows(0, entry))
            self.assertTrue(decide_pdf_group(entry, row, "excluded", "fp"))
            saved = restore_page_data(snapshot_page_data({0: entry}))[0]
            self.assertEqual(saved["ocr"], list(order[1:]))
            row = next(r for r in pdf_review_rows(0, saved) if r["state"] == "excluded")
            self.assertTrue(decide_pdf_group(saved, row, "restore", "fp"))
            self.assertEqual(len(saved["ocr"]), 3)

    def test_scan_reports_ocr_failure_but_keeps_shapes(self):
        engine = Mock()
        engine.recognize.side_effect = RuntimeError("private")
        hits, result, issues = run_check(["__SEAL_DETECTION__"], engine)
        self.assertIn("印章文字未检查", issues[0])
        self.assertIn("印章", {h["rule"] for h in hits})
        self.assertIn("第 1 页", incomplete_message(result))
        self.assertNotIn("private", str(issues))

    def test_seal_cannot_join_two_different_replacements(self):
        other = dict(self.word, rect=QRectF(6, 23, 15, 10), replace_text="乙")
        hits = effective_entry(dict(ocr=[self.seal, other, self.word], manual=[]))["ocr"]
        self.assertCountEqual([h["replace_text"] for h in hits], ["", "甲", "乙"])
        self.assertIn(other, hits)
        self.assertIn(self.word, hits)

    def test_offset_print_does_not_extend_signature_into_neighbor(self):
        ink = dict(self.print, rect=QRectF(30, 5, 36, 33), origin="ink", rule="手写签名")
        combined = effective_entry(dict(ocr=[self.print], manual=[ink]))
        self.assertFalse(any(h["rect"].contains(58, 2) for row in combined.values() for h in row))

    def test_word_in_two_offset_marks_cannot_bridge_their_corners(self):
        stamp = dict(self.print, rect=QRectF(0, 0, 40, 40))
        word = dict(self.word, rect=QRectF(24, 22, 15, 10), replace_text="")
        pen = QRectF(20, 6, 42, 39)
        proposal = grouped_parts([pen], "", "pen", rule="手写签名", origin="ink",
                                 status="suggested", action="scan", rule_id="pen", kind="quick")
        for order in permutations([stamp, word, proposal[0]]):
            entry = dict(ocr=[], manual=[])
            apply_scan_groups(entry, deduplicate_rects(dedup_page_rects(list(order))))
            row = next(r for r in pdf_review_rows(0, entry) if r.get("ink"))
            self.assertTrue(decide_pdf_group(entry, row, "confirmed", "fp"))
            for current in (entry, restore_page_data(snapshot_page_data({0: entry}))[0]):
                self.assertEqual(len(list(pdf_review_rows(0, current))), 3)
                boxes = [h["rect"] for layer in effective_entry(current).values() for h in layer]
                self.assertCountEqual(boxes, [stamp["rect"], pen])
                self.assertFalse(any(r.contains(58, 2) or r.contains(5, 43) for r in boxes))

    def test_two_wrapped_words_under_seal_keep_labels_even_with_unlabelled_hits(self):
        marks = [dict(self.seal, rect=QRectF(0, 0, 90, 90))]
        words = []
        for y, text in [(10, "甲"), (42, "乙")]:
            words.extend(grouped_parts([QRectF(10, y, 42, 12), QRectF(5, y+16, 30, 12)],
                                       text, "word-" + text, rule="自定义关键词"))
        plain = [dict(self.word, rect=QRectF(12, y, 12, 10), replace_text="")
                 for y in (11, 43)]
        for hits in (marks + plain + words, words + plain + marks):
            visible = effective_entry(dict(ocr=hits, manual=[]))["ocr"]
            self.assertCountEqual([(h["replace_text"], h["rect"]) for h in visible],
                                  [(h["replace_text"], h["rect"]) for h in marks + words])

    def test_proposals_restore_to_review_only_even_when_overlapping(self):
        for origin in ("ink", "enhance"):
            entry = dict(ocr=[], manual=[])
            candidate = grouped_parts([self.word["rect"]], "", "candidate", origin=origin,
                                      status="suggested", action="scan", rule_id="id",
                                      kind="quick", rule="手写签名" if origin == "ink" else "文字")
            apply_scan_groups(entry, [self.seal] + candidate)
            self.assertEqual(entry["ocr"], [self.seal])
            self.assertIn("尚未确认", pending_message({0: entry}))
            row = next(r for r in pdf_review_rows(0, entry) if r.get(origin))
            self.assertTrue(row["needs_preview"])
            self.assertTrue(decide_pdf_group(entry, row, "excluded", "fp"))
            entry = restore_page_data(snapshot_page_data({0: entry}))[0]
            row = next(r for r in pdf_review_rows(0, entry) if r["state"] == "excluded")
            self.assertFalse(decide_pdf_group(entry, row, "restore", "changed"))
            self.assertTrue(decide_pdf_group(entry, row, "restore", "fp"))
            self.assertEqual(entry["manual"], [])
            row = next(r for r in pdf_review_rows(0, entry) if r.get(origin))
            self.assertTrue(row["needs_preview"])
            self.assertTrue(decide_pdf_group(entry, row, "confirmed", "fp"))
            self.assertEqual(entry["manual"][0]["origin"], origin)
            self.assertEqual(entry["_pending"], [])

    def test_word_does_not_search_for_pdf_detector_tokens(self):
        from privacyguard.workers.word_worker import WordWorker
        worker = WordWorker(None, {}, ["__SEAL_DETECTION__", "__SIGNATURE_DETECTION__", "ABC"], "", "")
        self.assertEqual(worker.rules, ["ABC"])

    def test_printed_signature_label_keeps_its_punctuation_on_all_turns(self):
        from privacyguard.ink_diagnostics import make_sample
        with fitz.open(stream=make_sample(), filetype="pdf") as doc:
            for angle in (0, 90, 180, 270):
                page = doc[0]
                page.set_rotation(angle)
                label = page.search_for("经办人签字：")[0] * page.rotation_matrix
                pen = fitz.Rect(263, 100, 353, 140) * page.rotation_matrix
                for scale in (1., 1.5, 2.):
                    worker = OCRWorker("", ["__SIGNATURE_DETECTION__"], False, "", scale, 0, 0,
                                       signature_detection_enabled=True, pdf_bytes=doc.tobytes())
                    pages = {}
                    worker.page_result_signal.connect(pages.__setitem__)
                    with patch.object(worker, "_get_engine", side_effect=AssertionError) as engine:
                        worker.run()
                    engine.assert_not_called()
                    self.assertEqual(len(pages[0]), 1)
                    hit = pages[0][0]
                    self.assertEqual(hit["status"], "suggested")
                    bounds = fitz.Rect(hit["rect"].getCoords())
                    self.assertFalse(bounds.intersects(label))
                    self.assertTrue(bounds.contains(pen))

    def test_both_detectors_fail_visibly(self):
        with patch.object(cv2, "cvtColor", side_effect=cv2.error("private")):
            _, result, issues = run_check(["__SEAL_DETECTION__", "__SIGNATURE_DETECTION__"], Mock())
        self.assertIn("印章检测失败", issues[0])
        self.assertIn("签名手印检测失败", issues[0])
        self.assertEqual(result["__scan_meta__"]["completed"], [])

    def test_no_seal_text_in_debug_log(self):
        engine = Mock()
        engine.recognize.return_value = [Mock(text="法院保密甲")]
        with patch("privacyguard.ocr.seal_detection.logger.debug") as log:
            hits, _, _ = run_check(["__SEAL_DETECTION__"], engine)
        self.assertTrue(log.called)
        self.assertNotIn("法院保密", str(log.call_args_list))
        self.assertEqual({h["rule"] for h in hits}, {"印章", "自定义关键词"})
