# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Box selection should not pull a whole neighbour in through a thin edge."""

import unittest
from unittest.mock import Mock

import fitz

from privacyguard.utils.pdf_regions import region_prompt_text


class RegionPromptTests(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open()
        self.addCleanup(self.doc.close)
        self.page = self.doc.new_page(width=450, height=320)
        self.page.insert_text((32, 97), "原告顾予宁，已到庭。", fontname="china-s", fontsize=16)
        self.page.insert_text((32, 130), "预算2025年公告", fontname="china-s", fontsize=16)
        self.page.insert_text((32, 165), "(Jane Doe), filed.", fontsize=16)

    def check_selection(self, word, padding):
        original = self.page.search_for(word)[0]
        clip = (original + padding) * self.page.rotation_matrix
        coords = tuple(clip)
        self.assertEqual(region_prompt_text(self.page, clip), word)
        self.assertEqual(tuple(clip), coords)

    def test_adjacent_letters_numbers_and_punctuation_on_all_rotations(self):
        before = self.page.get_text()
        for rotation in (0, 90, 180, 270):
            self.page.set_rotation(rotation)
            for word in ("顾予", "顾予宁", "2025年", "Jane Doe"):
                with self.subTest(rotation=rotation, word=word):
                    self.check_selection(word, (-0.8, -1, 0.8, 1))
        self.assertEqual(self.page.get_text(), before)

    def test_contact_with_previous_and_next_line_and_crop_offset(self):
        self.page.insert_text((32, 77), "另一个名字", fontname="china-s", fontsize=16)
        self.page.set_cropbox(fitz.Rect(20, 20, 420, 270))
        box = self.page.search_for("原告顾予宁，已到庭。")[0]
        box.y0 = self.page.search_for("另一个名字")[0].y1 - 1
        box.y1 = self.page.search_for("预算")[0].y0 + 1
        for rotation in (0, 90, 180, 270):
            self.page.set_rotation(rotation)
            self.assertEqual(region_prompt_text(self.page, box * self.page.rotation_matrix), "原告顾予宁，已到庭。")

    def test_does_not_shorten_a_tightly_selected_keyword(self):
        self.check_selection("顾予宁", (3, 3, -3, -3))
        self.check_selection("2025年", (1.2, 1.2, -1.2, -1.2))
        self.check_selection("顾", (6, 0, -6, 0))

    def test_ambiguous_band_between_two_words_does_not_drop_both(self):
        x = self.page.search_for("原告")[0].x1
        box = fitz.Rect(x - 1, 83, x + 1, 99)
        self.assertEqual(region_prompt_text(self.page, box), self.page.get_text(clip=box).strip())
        self.assertEqual(region_prompt_text(self.page, fitz.Rect(200, 5, 220, 25)), "")

    def test_preserves_internal_spaces_and_independent_lines(self):
        self.page.insert_text((26, 205), "Jane  Doe")
        self.page.insert_text((26, 226), "Alice  Foo")
        clip = fitz.Rect(24, 191, 171, 230)
        self.assertEqual(region_prompt_text(self.page, clip), "Jane  Doe\nAlice  Foo")

    def test_untrusted_mapping_preserves_editable_text(self):
        page = Mock(rotation=0)
        tp = page.get_textpage.return_value
        tp.extractText.return_value = "原告顾予宁\n"
        for raw in ({}, {"blocks": []}, {"blocks": [{"lines": [{"spans": [{}]}]}]}):
            tp.extractRAWDICT.return_value = raw
            self.assertEqual(region_prompt_text(page, fitz.Rect(0, 0, 120, 20)), "原告顾予宁")
        tp.extractRAWDICT.side_effect = RuntimeError()
        self.assertEqual(region_prompt_text(page, fitz.Rect(0, 0, 120, 20)), "原告顾予宁")
