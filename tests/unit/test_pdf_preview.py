# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Exercise physical pixel budgets independently of logical hit coordinates."""

import math
import unittest
from types import SimpleNamespace

from privacyguard.ui.pdf_preview import (
    PAGE_PIXELS,
    THUMB_PIXELS,
    display_ratio,
    grid_cache_matches,
    trim_thumbnails,
)


class DisplayTests(unittest.TestCase):
    def test_ordinary_pages_and_oversized_paper(self):
        for dpr, expected in [(0.75, 1), (1, 1), (1.25, 1.25), (1.5, 1.5), (3, 2)]:
            self.assertAlmostEqual(display_ratio(595, 842, dpr), expected)
        for w, h in [(1800, 2400), (9100.2, 6400.3), (60000, 7), (3, 50000), (180, 16000)]:
            for thumb in (False, True):
                ratio = display_ratio(w, h, 2, thumbnail=thumb)
                self.assertGreater(ratio, 0)
                self.assertLessEqual(round(max(w, h) * ratio), 16000)
                self.assertLessEqual(
                    math.ceil(w * ratio) * math.ceil(h * ratio), THUMB_PIXELS if thumb else PAGE_PIXELS
                )
        for value in (float("inf"), float("nan"), 0, -1):
            for invalid in [(value, 50, 1), (40, value, 1), (40, 50, value)]:
                with self.assertRaises(ValueError):
                    display_ratio(*invalid)

    def test_grid_invalidated_on_screen_change_even_with_same_zoom(self):
        rect = SimpleNamespace(width=595, height=842)
        canvas = SimpleNamespace(devicePixelRatioF=lambda: 1.5)
        pm = SimpleNamespace(devicePixelRatio=lambda: 1.5)
        self.assertTrue(grid_cache_matches((0.7, pm), 0.7, rect, canvas))
        self.assertFalse(grid_cache_matches(None, 0.7, rect, canvas))
        self.assertFalse(grid_cache_matches((0.7, pm), 0.8, rect, canvas))
        canvas.devicePixelRatioF = lambda: 1.25
        self.assertFalse(grid_cache_matches((0.7, pm), 0.7, rect, canvas))

    def test_cache_bounded_by_count_and_rgba_memory(self):
        pm = SimpleNamespace(width=lambda: 1024, height=lambda: 1024, depth=lambda: 32)
        cache = {i: (1.0, pm) for i in range(14)}
        order = list(cache)
        trim_thumbnails(cache, order, 60)
        self.assertEqual(order, list(range(4, 14)))
        self.assertEqual(list(cache), order)
        trim_thumbnails(cache, order, 3)
        self.assertEqual(order, [11, 12, 13])
        self.assertEqual(list(cache), order)
