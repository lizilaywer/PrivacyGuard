# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Exercise the actual matcher and page quotas using only synthetic OCR records."""
import math
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.person_name import build_person_name_pattern
from privacyguard.ocr.scan_orientation import ScanFrame
from privacyguard.ocr.watermark_candidates import InterferencePage, _matches
from privacyguard.ocr.watermark_read import ReadPass
from privacyguard.utils.literal_keywords import KEYWORD_RULE, compile_keyword_patterns
from privacyguard.utils.watermark_proposals import is_proposal


_READ = "privacyguard.ocr.watermark_read.read_interference"
_PHONE = r"(?<!\d)(1[3-9]\d{9})(?!\d)"
_PAGE = QRectF(0, 0, 240, 240)


def _row(y, text):
    right = 10+12*len(text)
    return OCRResult(text, [[10, y], [right, y], [right, y+12], [10, y+12]],
                     [], .98, "rapidocr", 0, .99)


def _frame(turn=0, uncertain=False):
    w, h = (60, 160) if turn % 180 else (160, 60)
    return ScanFrame((25.5, 30.5, 25.5+w, 30.5+h), turn, uncertain)


def _worker(terms=None, *, rules=(), targeted=False):
    replacements = {"材料": "甲"} if terms is None else terms
    worker = Mock(scan_scale=2, rules=rules, keyword_patterns=compile_keyword_patterns(replacements),
                  keyword_replace_map=replacements, keyword_label="全文查找" if targeted else KEYWORD_RULE)
    worker.isInterruptionRequested.return_value = False
    worker._classify_rule.return_value = "银行卡号"

    def measure(box, text, span, img_region):
        x, y = box[0]
        start, end = span
        return QRectF(x/2+6*start, y/2, 6*(end-start), 6)

    worker.calculate_sub_rect.side_effect = measure
    return worker


class TestWatermarkCandidates(unittest.TestCase):
    def setUp(self):
        self.image = np.full((120, 320, 3), 255, dtype=np.uint8)
        self.image[5, 7] = 0
        self.owner = Mock()
        self.owner.call.side_effect = lambda fn: fn()
        self.engine = Mock()
        self.engine.recognize_lines.return_value = [("材料", .99)]
        self.worker = _worker()
        self.view = ReadPass(self.image, [_row(32, "相关材料")], 0., used=1)

    def matches(self, worker=None, *, turn=0, deep=False, bounds=_PAGE):
        return _matches(worker or self.worker, self.owner, self.view, _frame(turn), bounds, deep)

    def read(self, page, *, frame=None, pixels=None, records=()):
        page.read(self.worker, self.owner, self.engine, frame or _frame(),
                  self.image if pixels is None else pixels, records, _PAGE)

    def test_keyword_on_rotated_mixed_clip_projects_once(self):
        expected = {0: (42.5, 46.5, 12, 6), 90: (63.5, 47.5, 6, 12),
                    180: (156.5, 68.5, 12, 6), 270: (41.5, 161.5, 6, 12)}
        for turn, rect in expected.items():
            with self.subTest(turn=turn):
                hit, = self.matches(turn=turn)
                self.assertEqual(hit["rect"].getRect(), rect)
                self.assertEqual(hit.get("reading_turn", 0), turn)
                self.assertTrue(is_proposal(hit))
                self.assertEqual((hit["rule"], hit["kind"], hit["action"], hit["replace_text"]),
                                 (KEYWORD_RULE, "quick", "scan", "甲"))
                self.assertNotIn("材料", repr(hit))
        clipped, = self.matches(bounds=QRectF(0, 0, 50, 50))
        self.assertEqual(clipped["rect"].getRect(), (42.5, 46.5, 7.5, 3.5))
        self.assertFalse(self.matches(bounds=QRectF(0, 0, 40, 40)))

    def test_deep_deskew_then_quarter_turn(self):
        self.view.angle = 1.4
        hit, = self.matches(turn=90, deep=True)
        self.assertEqual(hit["kind"], "deep")
        a = math.radians(self.view.angle)
        c, s = math.cos(a), math.sin(a)
        points = []
        for x, y in [(34, 32), (58, 32), (34, 44), (58, 44)]:
            u = (x-160)*c - (y-60)*s + 160
            v = (x-160)*s + (y-60)*c + 60
            points.append((25.5+(120-v)/2, 30.5+u/2))
        xs, ys = zip(*points)
        for actual, expected in zip(hit["rect"].getCoords(), (min(xs), min(ys), max(xs), max(ys))):
            self.assertAlmostEqual(actual, expected)

    def test_literal_phrase_and_conflicting_replacements(self):
        self.view.rows = [_row(18, "2025 年预算"), _row(55, "2026年新预算")]
        hit, = self.matches(_worker({"2025年": "2026"}, targeted=True))
        self.assertEqual((hit["action"], hit["replace_text"], hit["rect"].width()),
                         ("targeted", "2026", 36))
        self.assertFalse(hit["conflict"])
        hit, = self.matches(_worker({"2025年": "甲", "年预算": "乙"}))
        self.assertTrue(hit["conflict"])
        self.assertTrue(is_proposal(hit))

    def test_two_parts_one_label_no_join_across_missing_row_or_table(self):
        self.view.rows = [_row(26, "请及时提"), _row(46, "交材料")]
        worker = _worker({"提交": "乙"})
        hits = self.matches(worker)
        self.owner.call.assert_called_once()
        self.assertEqual([h["part"] for h in hits], [0, 1])
        self.assertEqual([h["rect"].getRect() for h in hits],
                         [(48.5, 43.5, 6, 6), (30.5, 53.5, 6, 6)])
        self.assertEqual(len({h["group"] for h in hits}), 1)
        self.assertEqual(sorted(h["replace_text"] for h in hits), ["", "乙"])
        self.assertTrue(all(is_proposal(h) for h in hits))
        self.view._skipped = ((42, 10, 64),)
        self.assertFalse(self.matches(worker))
        self.view._skipped = ()
        self.image[42:44, :280] = 0
        self.assertFalse(self.matches(worker))

    def test_missing_part_or_wrong_page_must_not_emit_half_a_name(self):
        self.view.rows = [_row(26, "原告刘德"), _row(46, "华，男")]
        worker = _worker({}, rules=[build_person_name_pattern()])
        self.assertEqual([h["rule"] for h in self.matches(worker)], ["称谓人名"]*2)
        self.assertFalse(self.matches(worker, bounds=QRectF(0, 0, 180, 51)))
        worker.calculate_sub_rect.side_effect = [QRectF(17, 13, 12, 6), None]
        self.assertFalse(self.matches(worker))

    def test_preset_phone_and_bank_checksum(self):
        self.view.rows = [_row(12, "电话1380000"), _row(32, "1234。")]
        hits = self.matches(_worker({}, rules=[_PHONE]))
        self.assertEqual([h["rule"] for h in hits], ["手机号码"]*2)
        self.assertTrue(all(not h["replace_text"] for h in hits))
        self.view.rows = [_row(26, "4111111111111111"), _row(66, "4111111111111112")]
        worker = _worker({}, rules=[r"(?<!\d)([1-9]\d{12,18})(?!\d)"])
        hit, = self.matches(worker)
        self.assertEqual((hit["rule"], hit["rect"].top()), ("银行卡号", 43.5))
        self.assertNotIn("4111111111111111", repr(hit))

    def test_per_page_budgets_count_low_scores_and_no_trigger(self):
        for deep, limit, blocks in [(False, 4, 2), (True, 64, 8)]:
            page = InterferencePage(deep)
            with self.subTest(deep=deep), patch(_READ, side_effect=[
                    ReadPass(self.image, [], 0., limited=True, used=limit-1), self.view]) as read:
                for _ in range(4):
                    self.read(page)
                self.assertEqual([c.kwargs for c in read.call_args_list],
                                 [dict(deep=deep, max_rows=n) for n in (limit, 1)])
                self.assertEqual((page.remaining, page.used, len(page.proposals)), (0, limit, 1))
                self.assertTrue(page.triggered and page.limited)
            page = InterferencePage(deep)
            with patch(_READ, return_value=None) as read:
                for _ in range(blocks+1):
                    self.read(page)
                self.assertEqual(read.call_count, blocks)
                self.assertFalse(page.triggered)
                self.assertTrue(page.limited)
                self.assertEqual(page.used, 0)

    def test_oversize_and_uncertain_blocks_do_not_consume_budget(self):
        large = np.broadcast_to(self.image[0, 0], (2000, 2000, 3))
        for deep in (False, True):
            page = InterferencePage(deep)
            with patch(_READ, return_value=None) as read:
                self.read(page, frame=_frame(90, True), records=self.view.rows)
                self.read(page, pixels=self.image[:40])
                read.assert_not_called()
                self.read(page, pixels=large)
                self.read(page, pixels=large)
                self.assertEqual(read.call_count, 1)
                self.assertEqual(page.pixels, 2_000_000)
                self.read(page, frame=_frame(0, True))
                self.assertEqual(read.call_count, 2 if deep else 1)

    def test_failed_read_seals_budget_and_never_covers_whole_block(self):
        initial = [dict(rect=QRectF(4, 5, 14, 6))]
        page = InterferencePage(False)
        with patch(_READ, side_effect=ValueError("SECRET")) as read, self.assertLogs(
                "privacyguard.ocr.watermark_candidates", level="DEBUG") as logs:
            self.read(page)
            self.read(page)
            read.assert_called_once()
        self.assertNotIn("SECRET", repr(logs.output))
        self.assertTrue(page.limited and page.triggered)
        self.assertEqual(page.remaining, 0)
        self.assertIs(page.finish(initial), initial)

    def test_interruption_propagates_and_cancelled_results_are_not_added(self):
        page = InterferencePage(False)
        with patch(_READ, side_effect=InterruptedError()), self.assertRaises(InterruptedError):
            self.read(page)
        self.worker.isInterruptionRequested.return_value = True
        with patch(_READ, return_value=self.view):
            self.read(page)
        self.assertFalse(page.proposals)
        self.worker.calculate_sub_rect.assert_not_called()

    def test_never_join_separate_blocks_and_deduplicate_complete_results(self):
        page = InterferencePage(False)
        self.worker = _worker({"提交": "乙", "材料": "甲"})
        with patch(_READ, side_effect=[
                ReadPass(self.image, [_row(26, "请及时提")], 0., used=1),
                ReadPass(self.image, [_row(46, "交材料")], 0., used=1)]):
            self.read(page)
            self.read(page)
        initial = [dict(rect=QRectF(1, 2, 3, 4))]
        result = page.finish(initial)
        self.assertEqual(len(initial), 1)
        self.assertIs(result[0], initial[0])
        self.assertEqual([h["replace_text"] for h in result[1:]], ["甲"])
        self.assertIs(page.finish(result), result)
