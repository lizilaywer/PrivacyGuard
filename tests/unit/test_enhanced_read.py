# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Local synthetic fixtures for the optional enhancement pass and pale handwriting."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import fitz
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.enhanced_read import EnhancedPage, protect_faint_line
from privacyguard.ocr.scan_orientation import ScanFrame
from privacyguard.ocr.watermark_read import ReadPass
from privacyguard.utils.helpers_pdf import effective_pdf_export_masks
from privacyguard.utils.review_decisions import apply_scan_groups, decide_pdf_group, pdf_review_rows
from privacyguard.utils.watermark_proposals import is_proposal
from privacyguard.workers.ocr_worker import OCRWorker


def _page(rows=2):
    image = np.full((max(100, 42*rows + 20), 210, 3), 251, np.uint8)
    for index in range(rows):
        shade = 180 if index else 20
        for j in range(3):
            x, y = 22+23*j, 16+42*index
            cv2.rectangle(image, (x, y), (x+16, y+16), (shade,)*3)
            cv2.line(image, (x+8, y), (x+8, y+16), (shade,)*3)
    return image


def _row(text, n=0, score=.99):
    top = 13 + n * 42
    return OCRResult(text, [(18, top), (89, top), (89, top+23), (18, top+23)],
                     [], score, "rapidocr", 0, .99)


class _Reader:
    def __init__(self, *, fail=False):
        self.originals = []
        self.crops = []
        self.fail = fail

    def recognize(self, image):
        self.originals.append(image.copy())
        return [_row("长明镇")]

    def recognize_lines(self, crops):
        if all(crop.shape[0] >= 48 for crop in crops):
            # The existing native-grid verification independently reruns
            # small printed keywords. It receives enlarged, coloured crops.
            return [("长明镇", .99) for _ in crops]
        self.crops.extend(crops)
        if self.fail:
            raise RuntimeError("never log this")
        return [("青林乡", .99) for _ in crops]


def _worker(enhance=True, *, image=None, targeted=False, deep=False):
    source = None
    if image is not None:
        with fitz.open() as doc:
            h, w = image.shape[:2]
            page = doc.new_page(width=w, height=h)
            page.insert_image(page.rect, stream=cv2.imencode(".png", image)[1].tobytes())
            source = doc.tobytes()
    worker = OCRWorker("", [], enhance, "长明镇\n青林乡", 1., 0., 0., pdf_bytes=source,
                       rule_name_pairs=[("全文查找", ".")] if targeted else [],
                       deep_page=0 if deep else None)
    worker.keyword_replace_map["青林乡"] = "乙地"
    return worker


def _run(enhance, engine, **kwargs):
    worker = _worker(enhance, image=_page(), **kwargs)
    results, state = {}, {}
    worker.page_result_signal.connect(lambda i, hits: results.update({i: hits}))
    worker.finished_signal.connect(state.update)
    with patch.object(worker, "_get_engine", return_value=engine):
        worker.run()
    assert not state["__scan_meta__"]["failed"]
    return results[0], state["__scan_meta__"]


class EnhancementTests(unittest.TestCase):
    def test_first_pass_unchanged_new_hit_pending_and_not_exported(self):
        reader = _Reader()
        original, _ = _run(False, reader)
        self.assertEqual(len(original), 1)
        self.assertFalse(reader.crops)
        updated, _ = _run(True, reader)
        self.assertEqual(updated[:-1], original)
        self.assertEqual(len(reader.originals), 2)
        np.testing.assert_array_equal(reader.originals[0], reader.originals[1])
        crop, = reader.crops
        self.assertLess(crop.shape[0], 30)
        self.assertEqual(set(np.unique(crop)), {0, 255})
        candidate = updated[-1]
        self.assertTrue(is_proposal(candidate))
        self.assertEqual((candidate["origin"], candidate["action"]), ("enhance", "scan"))
        self.assertNotIn("青林乡", repr(candidate))
        self.assertTrue(candidate["rect"].contains(QRectF(22, 58, 63, 17)))
        entry = {"manual": [], "ocr": []}
        apply_scan_groups(entry, updated)
        self.assertEqual(entry["_pending"], [candidate])
        before = effective_pdf_export_masks({0: entry})[0]
        self.assertEqual(before["ocr"] + before["manual"], original)
        row = next(r for r in pdf_review_rows(0, entry) if r["source"] == "_pending")
        self.assertIn("增强", row["label"])
        self.assertTrue(decide_pdf_group(entry, row, "confirmed", "doc"))
        self.assertEqual(entry["manual"][0]["replace_text"], "乙地")

    def test_targeted_replacement_and_deep_page_are_isolated(self):
        targeted, _ = _run(True, _Reader(), targeted=True)
        self.assertEqual(targeted[-1]["action"], "targeted")
        self.assertEqual(targeted[-1]["rule"], "全文查找")
        self.assertTrue(is_proposal(targeted[-1]))
        before, _ = _run(False, _Reader(), deep=True)
        after, _ = _run(True, _Reader(), deep=True)
        self.assertEqual(after, before)
        self.assertFalse(any(h.get("origin") == "enhance" for h in after))

    def test_watermark_proposal_wins_same_position(self):
        with patch("privacyguard.ocr.watermark_read._interference", return_value=True):
            before, _ = _run(False, _Reader())
            after, _ = _run(True, _Reader())
        self.assertTrue(any(h.get("origin") == "watermark" for h in before))
        self.assertEqual(after, before)

    def test_failed_pass_preserves_primary_and_reports_anonymous_issue(self):
        before, _ = _run(False, _Reader())
        after, meta = _run(True, _Reader(fail=True))
        self.assertEqual(before, after)
        self.assertIn("图像增强补读未完成", str(meta["issues"]))
        self.assertNotIn("never log", str(meta))

    def test_no_repeat_of_clean_rows_or_mutation_and_quota(self):
        image, worker, engine = _page(12), _worker(), _Reader()
        saved = image.copy()
        page = EnhancedPage()
        frame = ScanFrame((0, 0, image.shape[1], image.shape[0]))
        owner = SimpleNamespace(call=lambda fn: fn())
        page.read(worker, owner, engine, frame, image, [_row("长明镇", n) for n in range(12)],
                  QRectF(0, 0, 300, 900), self.fail)
        self.assertFalse(engine.crops)
        for _ in range(3):
            page.read(worker, owner, engine, frame, image, [], QRectF(0, 0, 300, 900), self.fail)
        self.assertEqual((len(engine.crops), page.remaining), (6, 0))
        self.assertEqual(len(page.proposals), 6)
        np.testing.assert_array_equal(saved, image)

    def test_rotation_origin_and_cancel(self):
        image, worker, engine = _page(), _worker(), _Reader()
        frame = ScanFrame((10., 20., 110., 230.), 90)
        page = EnhancedPage()
        args = (worker, SimpleNamespace(call=lambda fn: fn()), engine, frame, image,
                [_row("长明镇"), _row("错认词", 1, .62)], QRectF(0, 0, 120, 250), self.fail)
        page.read(*args)
        hit, = page.proposals
        self.assertEqual(hit["reading_turn"], 90)
        self.assertTrue(hit["rect"].contains(frame.page_rect(QRectF(32, 78, 63, 17))))
        interrupted = EnhancedPage()
        with patch.object(worker, "isInterruptionRequested", return_value=True):
            interrupted.read(*args)
        self.assertFalse(interrupted.proposals)
        self.assertEqual(interrupted.remaining, 6)

    def test_wrapped_pair_stays_indivisible_and_does_not_enter_original_hits(self):
        worker = OCRWorker("", [], True, "提交", 1., 0., 0.)
        worker.keyword_replace_map["提交"] = "甲"
        image = np.full((100, 210, 3), 255, np.uint8)
        image[5, 5] = 0
        rows = [_row("请签提"), _row("交材料")]
        rows[1].box = [(x, y+28) for x, y in rows[1].box]
        view = ReadPass(image, rows, 0., used=2)
        args = (worker, SimpleNamespace(call=lambda fn: fn()), _Reader(), ScanFrame((0, 0, 210, 100)),
                image, [], QRectF(0, 0, 210, 100), self.fail)
        with patch("privacyguard.ocr.watermark_read.read_interference", return_value=view):
            page = EnhancedPage()
            page.read(*args)
            self.assertEqual([p["part"] for p in page.proposals], [0, 1])
            self.assertEqual(len({p["group"] for p in page.proposals}), 1)
            self.assertEqual(sorted(p["replace_text"] for p in page.proposals), ["", "甲"])
            self.assertTrue(all(is_proposal(p) for p in page.proposals))
            view._skipped = ((39, 15, 105),)
            page = EnhancedPage()
            page.read(*args)
            self.assertFalse(page.proposals)


class FaintInkTests(unittest.TestCase):
    def test_short_baseline_must_agree_with_both_sides_and_white_neighbors(self):
        image = np.full((75, 192, 3), 251, np.uint8)
        for x in range(76, 174, 20):
            cv2.rectangle(image, (x, 16), (x+14, 50), (210,)*3, 2)
        box = [(7, 11), (187, 11), (187, 66), (7, 66)]
        baseline = QRectF(76, 48, 95, 3)

        def restore(rect):
            return protect_faint_line(image, box, "12345", (0, 5), 1., rect)

        self.assertTrue(restore(baseline).contains(QRectF(75, 15, 97, 36)))
        wrong_start = QRectF(30, 48, 141, 3)
        self.assertIs(restore(wrong_start), wrong_start)
        wrong_end = QRectF(76, 48, 55, 3)
        self.assertIs(restore(wrong_end), wrong_end)
        box = [(71, 15), (176, 15), (176, 58), (71, 58)]
        self.assertTrue(restore(baseline).contains(QRectF(75, 15, 97, 36)))
        image[13, 64:175] = 213
        self.assertIs(restore(baseline), baseline)

    def test_only_an_isolated_whole_line_can_be_expanded(self):
        row = _row("青林乡", 1)
        image = _page()
        initial = QRectF(20, 60, 11, 6)

        def protect(data, text="青林乡", span=(0, 3)):
            return protect_faint_line(data, row.box, text, span, 1., initial)

        measured = protect(image)
        self.assertTrue(measured.contains(initial))
        self.assertTrue(measured.contains(QRectF(22, 58, 63, 17)))
        self.assertTrue(QRectF(18, 55, 71, 23).contains(measured))
        self.assertIs(protect(image, span=(1, 3)), initial)
        self.assertIs(protect(image, "乡", (0, 1)), initial)
        self.assertIs(protect(np.full_like(image, 248)), initial)
        for kind in ("stamp", "line", "neighbor", "watermark", "dark"):
            other = image.copy()
            if kind == "stamp":
                other[60:73, 39:42] = (134, 137, 198)
            if kind == "line":
                other[68:69, :] = 145
            if kind == "neighbor":
                other[54:56, 42:58] = 163
            if kind == "watermark":
                cv2.line(other, (30, 47), (69, 80), (195,)*3, 3)
            if kind == "dark":
                other[65:67, 60:68] = 15
            with self.subTest(kind=kind):
                self.assertIs(protect(other), initial)
