# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Long, dense scans with known source geometry and fixed line readings."""

import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr import dense_retry
from privacyguard.utils.literal_keywords import KEYWORD_RULE, compile_keyword_patterns


class DenseAgreement(unittest.TestCase):
    def test_full_glyph_drift_requires_long_context_and_a_double_height_detection(self):
        primary = (QRectF(10, 12, 40, 42), ("材料",), KEYWORD_RULE)
        recovered = (QRectF(31, 13, 40, 20), ("材料",), KEYWORD_RULE)
        bounds = recovered[0].getRect()
        for long, expected in ((False, primary), (True, recovered)):
            proofs = {bounds, ("context", bounds)} if long else {bounds}
            result = dense_retry.reconcile([primary], [recovered], {primary[0].getRect()}, proofs)
            self.assertEqual(result, [expected])

    def test_faint_connected_tip_beyond_row_projection(self):
        image = np.full((70, 80, 3), 255, np.uint8)
        image[23:29, 42:46] = 120
        image[26:46, 40:56] = 0
        bounds = dense_retry._outer_ink(image, (5, 26, 56, 46), (39, 25, 18, 22), False, True)
        self.assertEqual(bounds[1], 23)
        self.assertEqual(bounds[3], 24)

    def test_context_must_match_on_the_same_line(self):
        box = [(5., 10.), (100., 10.), (100., 30.), (5., 30.)]
        matrix = np.eye(2, 3)
        for raw, y, agrees in [("应提交材料原件", 10, True), ("请出示材料复印件", 10, False),
                               ("应提交材料原件", 50, False)]:
            found = dense_retry._agrees([(box, raw, [])], (5, y, 100, y+20), "应提交材料原件", 3, 5, matrix)
            self.assertEqual(found, agrees)


def _scan(angle=1.4, count=14, *, ruling=False):
    image = np.full((700, 620, 3), 255, np.uint8)
    records = []
    for i in range(count):
        y = 120 + i*24
        for x in range(76, 516, 22):
            image[y:y+20, x:x+2] = 0
            image[y:y+20, x+16:x+18] = 0
            for top in (y, y+9, y+18):
                image[top:top+2, x:x+18] = 0
        box = [[76, y], [512, y], [512, y+20], [76, y+20]]
        records.append((box, "文"*20, []))
    if ruling:
        image[262, 51:548] = 0
    rotation = cv2.getRotationMatrix2D((310, 350), angle, 1)
    tilted = cv2.warpAffine(image, rotation, (620, 700), borderValue=(255,)*3)
    return tilted, records, rotation


def _reader(weak=None):
    # The two fragments fall into different recognition batches.
    texts = ["文"*20]*14
    texts[5] = "文"*19 + "提"
    texts[6] = "交" + "文"*19
    texts[9] = "文"*5 + "材料" + "文"*13
    answers = iter((text, .95 if i == weak else .99) for i, text in enumerate(texts))
    engine = Mock()
    engine.recognize_lines.side_effect = lambda batch: [next(answers) for _ in batch]
    return engine


class DenseRetryTests(unittest.TestCase):
    def read(self, image, records, engine, stopped=lambda: False):
        terms = compile_keyword_patterns(["提交", "材料"])
        return dense_retry.retry(image, records, (19, 17, 329, 367), 2, terms, engine, stopped)

    def test_two_source_positions_one_pending_replacement(self):
        for angle, count in ((1.4, 14), (-1.4, 12)):
            with self.subTest(angle=angle, count=count):
                image, records, rotation = _scan(angle, count)
                singles, pairs = self.read(image, records, _reader())
                (box, keys, rule), = singles
                self.assertIsInstance(box, QRectF)
                self.assertEqual((keys, rule), (("材料",), KEYWORD_RULE))
                pair, = pairs
                self.assertEqual(pair.term, "提交")
                masks = pair.masks({"提交": "甲"})
                self.assertEqual(len(masks), 2)
                self.assertEqual({m["status"] for m in masks}, {"suggested"})
                self.assertEqual(sum(m["replace_text"] == "甲" for m in masks), 1)
                # Source glyph centres, transformed independently of retry's deskew angle.
                points = np.array([[503, 250, 1], [85, 274, 1], [206, 346, 1]])
                actual = [mask["rect"] for mask in masks] + [box]
                for rect, (x, y) in zip(actual, (points @ rotation.T)/2 + [19, 17]):
                    self.assertAlmostEqual(rect.center().x(), x, delta=1)
                    self.assertAlmostEqual(rect.center().y(), y, delta=1)
                    self.assertLess(rect.height(), 14)
                    self.assertLess(rect.width(), 25 if rect is box else 14)

    def test_rule_blocks_only_the_pair(self):
        image, records, _ = _scan(ruling=True)
        singles, pairs = self.read(image, records, _reader())
        self.assertEqual([item[1] for item in singles], [("材料",)])
        self.assertFalse(pairs)

    def test_low_confidence_on_either_side_prevents_join(self):
        image, records, _ = _scan()
        for weak in (5, 6):
            with self.subTest(weak=weak):
                singles, pairs = self.read(image, records, _reader(weak))
                self.assertTrue(singles)
                self.assertFalse(pairs)

    def test_cancelled_before_and_during_read(self):
        image, records, _ = _scan()
        engine = _reader()
        self.assertEqual(self.read(image, records, engine, lambda: True), ([], []))
        engine.recognize_lines.assert_not_called()
        with self.assertRaises(InterruptedError):
            self.read(image, records, engine, lambda: engine.recognize_lines.called)
        engine.recognize_lines.assert_called_once()

    def test_pixel_cap_before_rotation_or_ocr(self):
        image, records, _ = _scan()
        huge = np.broadcast_to(image[:1, :1], (2000, 1600, 3))
        engine = _reader()
        with patch.object(dense_retry, "_angle") as angle:
            self.assertEqual(self.read(huge, records, engine), ([], []))
            angle.assert_not_called()
        engine.recognize_lines.assert_not_called()

    def test_row_budget_before_ocr(self):
        image, records, _ = _scan()
        engine = _reader()
        page = np.broadcast_to(image[:1, :1], (1500, 1200, 3))
        rows = [(20, y, 1180, y+50) for y in range(20, 1420, 60)]
        with patch.object(dense_retry, "_rows", return_value=rows):
            self.assertEqual(self.read(page, records, engine), ([], []))
        engine.recognize_lines.assert_not_called()

    def test_replacing_a_tall_original_needs_independent_evidence(self):
        original = (QRectF(20, 20, 24, 24), ("材料",), KEYWORD_RULE)
        measured = (QRectF(21, 26, 22, 11), ("材料",), KEYWORD_RULE)
        flagged = original[0].getRect()
        corroborated = {measured[0].getRect()}
        for uncertain, proof, expected in (({flagged}, set(), original), (set(), corroborated, original),
                                           ({flagged}, corroborated, measured)):
            result = dense_retry.reconcile([original], [measured], uncertain, proof)
            self.assertEqual(result, [expected])
