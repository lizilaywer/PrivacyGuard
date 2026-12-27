# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Conservative handling of split printed keywords at nonstandard resolution."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr import print_reference as reference
from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.direction_retry import DirectionBudget
from privacyguard.ocr.scan_orientation import ScanFrame
from privacyguard.utils.literal_keywords import KEYWORD_RULE, compile_keyword_patterns


def _rows(scale):
    result = []
    for i, text in enumerate(("办理材料请核对全部内容", "窗口收取原件并核实", "申请人须及时办理提", "交", "本次登记资料已归档")):
        x, y = 12*scale, (12+15*i)*scale
        u, v = x+12*scale*len(text), y+12*scale
        result.append(OCRResult(text, [[x, y], [u, y], [u, v], [x, v]], [], .99, "test", 0, .99))
    return result


def _ink(box, text, span, image, scale):
    x, y = box[0]
    left, end = span
    return (x/scale+12*left, y/scale, 12*(end-left), 12), False


class PrintReference(unittest.TestCase):
    def setUp(self):
        self.primary = _rows(2)
        self.secondary = _rows(1.5)
        self.engine = SimpleNamespace(recognize=Mock(return_value=self.secondary))
        self.frame = ScanFrame((0, 0, 180, 120))
        self.budget = DirectionBudget()
        self.keywords = compile_keyword_patterns(["提交", "原件"])
        self.render = Mock(return_value=(np.full((180, 270, 3), 255, np.uint8), self.frame.clip))
        self.hits, self.pairs, self.review = [], [], set()

    def compare(self, *, dividers=(), stopped=lambda: False):
        with patch.object(reference, "ink_sub_rect", side_effect=_ink):
            return reference.compare(
                self.primary, self.keywords, 2, self.frame, self.budget, self.render, self.engine, stopped,
                SimpleNamespace(call=lambda fn: fn()), lambda *a, **k: None,
                self.hits, self.pairs, self.review, dividers)

    def test_existing_split_becomes_one_pending_group_without_new_single(self):
        hits, pairs = self.compare()
        self.assertFalse(hits)
        self.assertEqual([p.term for p in pairs], ["提交"])
        masks = pairs[0].masks({"提交": "已阅"})
        self.assertEqual(len(masks), 2)
        self.assertEqual({m["status"] for m in masks}, {"suggested"})
        self.assertEqual(sum(m["replace_text"] == "已阅" for m in masks), 1)
        self.assertEqual(self.budget.blocks, 2)

    def test_corroboration_does_not_duplicate_prior_group(self):
        _, self.pairs = self.compare()
        self.assertEqual(len(self.pairs), 1)
        self.assertEqual(len(self.compare()[1]), 1)

    def test_ordinary_lines_and_unrelated_keywords_do_not_render(self):
        self.primary[0].text = self.primary[1].text
        self.primary[0].box = [[x, y-30] for x, y in self.primary[1].box]
        self.assertFalse(self.compare()[1])
        self.primary = _rows(2)
        self.keywords = compile_keyword_patterns(["原件"])
        self.assertFalse(self.compare()[1])
        self.render.assert_not_called()

    def test_budget_uncertain_direction_and_cancellation_preserve_original(self):
        self.budget.pixels = 10
        self.assertIs(self.compare()[1], self.pairs)
        self.budget = DirectionBudget()
        self.assertIs(self.compare(stopped=lambda: True)[0], self.hits)
        self.frame = ScanFrame(self.frame.clip, 0, True)
        self.assertIs(self.compare()[1], self.pairs)
        self.render.assert_not_called()

    def test_disagreeing_transcript_or_shifted_block_cannot_supply_geometry(self):
        self.secondary[2].text = "其他申请人办理提"
        self.assertIs(self.compare()[1], self.pairs)
        self.render.return_value = (self.render.return_value[0], (.25, 0, 180, 120))
        self.assertIs(self.compare()[1], self.pairs)
        self.engine.recognize.assert_called_once()

    def test_existing_divider_survives_rerender(self):
        self.assertFalse(self.compare(dividers=((55, 10, 150),))[1])

    def test_repeated_or_unrelated_hits_cannot_be_moved(self):
        box = QRectF(59, 27, 24, 12)
        self.hits = [(box, ("原件",), KEYWORD_RULE)]*2 + [(box, ("原件",), "其他规则")]
        self.assertEqual(self.compare()[0], self.hits)

    def test_single_location_requires_unique_agreement_and_keeps_review(self):
        original = QRectF(59, 27, 24, 12)
        self.hits = [(original, ("原件",), KEYWORD_RULE)]
        self.review.add(original.getRect())
        changed = self.compare()[0][0][0]
        self.assertEqual(changed, QRectF(60, 27, 24, 12))
        self.assertIn(changed.getRect(), self.review)

    def test_reference_is_returned_to_original_sideways_coordinates(self):
        self.frame = ScanFrame((0, 0, 120, 180), 90)
        self.render.return_value = (np.full((270, 180, 3), 255, np.uint8), self.frame.clip)
        pairs = self.compare()[1]
        self.assertEqual(pairs[0].reading_turn, 90)
        self.assertEqual(tuple(pairs[0].parts[1]), (51., 12., 63., 24.))
