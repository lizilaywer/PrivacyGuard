# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

import unittest
from unittest.mock import Mock, patch

import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr.watermark_verify import WordChecks, _fit_edges
from privacyguard.utils.literal_keywords import KEYWORD_RULE


class LocalWords(unittest.TestCase):
    def setUp(self):
        self.image = np.full((140, 700, 3), 245, np.uint8)
        self.box = QRectF(40, 16, 20, 10)
        self.single = self.box, ("材料",), KEYWORD_RULE

    def test_never_offer_a_different_word_or_a_fragment(self):
        for reply in [("资材", .98), ("材料费", .99), ("材料", .6), ("材料", float("nan"))]:
            checker = WordChecks(True)
            read = lambda batch: [reply] * len(batch)
            self.assertEqual(checker.check([self.single], self.image, 2, read, lambda: False), [])
            self.assertTrue(checker.limited)
            self.assertEqual(checker.left, 19)

    def test_crop_in_context_not_replacement_text(self):
        reader = Mock(side_effect=[[("其他", .99)], [("材料", .99), ("料", .98)]])
        checker = WordChecks(True)
        result = checker.check([self.single], self.image, 2, reader, lambda: False)
        self.assertEqual(result, [(QRectF(35, 16, 20, 10), ("材料",), KEYWORD_RULE)])
        self.assertEqual(self.box.x(), 40)
        self.assertFalse(checker.limited)
        self.assertEqual(reader.call_count, 2)

    def test_cumulative_limits_width_and_raw_image(self):
        checker = WordChecks(False)
        def see(crops):
            for crop in crops:
                crop.fill(0)
            return [("材料", .96)] * len(crops)
        invalid = [(QRectF(-2, 1, 12, 10), "X", None), (QRectF(0, 0, 320, 65), "X", None)]
        self.assertFalse(checker.check(invalid, self.image, 2, see, lambda: False))
        for i in [1, 3, 0]:
            words = checker.check([self.single] * (1 if i == 1 else 5), self.image, 2, see, lambda: False)
            self.assertEqual(len(words), i)
        self.assertTrue(np.all(self.image == 245))

    def test_abort_or_short_results(self):
        checker = WordChecks(False)
        reader = Mock(return_value=[])
        with self.assertRaises(InterruptedError):
            checker.check([self.single], self.image, 2, reader, lambda: True)
        reader.assert_not_called()
        with self.assertRaises(ValueError):
            checker.check([self.single], self.image, 2, reader, lambda: False)

    def test_uniform_word_snaps_both_edges_before_local_read(self):
        for term, step, offsets in (("提交材料", 28, (6, 17)), ("5000", 14, (-8, 9))):
            image = np.full((64, 330, 3), 255, np.uint8)
            for j in range(8):
                x = 36+step*j
                image[13:35, x+3:x+step-3] = 55
                image[10:38:5, x+4:x+step-4] = 255
            left, right = 36+step*2, 36+step*6
            a, b = offsets
            box = QRectF(left+a, 11, 4*step+b-a, 25)
            fitted = _fit_edges(image, box, term, 1, True)
            self.assertEqual(fitted.getCoords(), (left, 11, right, 36))
            reader = Mock(return_value=[(term, .99)])
            found = WordChecks(True).check([(box, (term,), KEYWORD_RULE)], image, 1, reader, lambda: False)
            self.assertEqual(found[0][0], fitted)
            self.assertEqual(reader.call_args.args[0][0].shape[1], right-left+6)
            self.assertEqual(_fit_edges(image, box, "2025年", 1, True), box)
            self.assertEqual(_fit_edges(image, box, "A123", 1, True), box)

    def test_no_reposition_if_explicit_mask_adjustment_is_active(self):
        reader = Mock(return_value=[("甲", .99)])
        verify = WordChecks(True)
        self.assertEqual(verify.check([self.single], self.image, 2, reader,
                                      lambda: False, adjusted=True), [])
        reader.assert_called_once()

    def test_word_before_wrap_cannot_take_part_of_the_next_label(self):
        neighbor = QRectF(60, 16, 10, 10)
        expanded = QRectF(40, 16, 22, 10)
        reader = Mock(return_value=[("材料", .99)])
        with patch("privacyguard.ocr.watermark_verify._fit_edges", return_value=expanded):
            result = WordChecks(True).check([self.single], self.image, 2, reader,
                                            lambda: False, neighbors=[neighbor])
        self.assertEqual(result[0][0], self.box)
        self.assertEqual(reader.call_args.args[0][0].shape[1], 46)
        self.assertFalse(result[0][0].intersects(neighbor))
