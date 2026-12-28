# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

import unittest
from unittest.mock import Mock

import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr.watermark_verify import WordChecks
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
