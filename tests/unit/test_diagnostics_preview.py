# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Independent startup and image checks for the frozen offline self-test."""

import unittest
from types import SimpleNamespace

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from privacyguard.diagnostics import _verify_word_image


class PreviewProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-preview-tests"])

    def setUp(self):
        self.calls = []
        self.window = SimpleNamespace(_word_preview_ready=False, word_preview=SimpleNamespace(page=lambda: self))

    def runJavaScript(self, script, reply):
        self.calls.append((script, reply))
        if self.answer is not None:
            reply(self.answer)

    def test_cold_page_gets_its_own_budget_before_image_is_requested(self):
        self.answer = [True, 40, 30]
        QTimer.singleShot(260, lambda: setattr(self.window, "_word_preview_ready", True))
        times = _verify_word_image(self.window, page_timeout_ms=3000, image_timeout_ms=150)
        self.assertGreaterEqual(times["page_ms"], 150)
        self.assertEqual(len(self.calls), 1)
        for token in ("complete", "naturalWidth", "naturalHeight"):
            self.assertIn(token, self.calls[0][0])

    def test_failed_startup_is_distinct_from_missing_image(self):
        self.answer = [True, 40, 30]
        with self.assertRaisesRegex(AssertionError, "page not ready"):
            _verify_word_image(self.window, page_timeout_ms=140)
        self.assertFalse(self.calls)
        self.window._word_preview_ready = True
        self.answer = []
        with self.assertRaisesRegex(AssertionError, "missing image"):
            _verify_word_image(self.window, image_timeout_ms=160)

    def test_wrong_height_width_or_incomplete_image_fails(self):
        self.window._word_preview_ready = True
        for self.answer in ([True, 40, 0], [True, 39, 30], [False, 40, 30]):
            with self.subTest(answer=self.answer), self.assertRaisesRegex(AssertionError, "wrong size"):
                _verify_word_image(self.window, image_timeout_ms=130)

    def test_late_callback_after_timeout_does_not_touch_a_new_loop(self):
        self.window._word_preview_ready = True
        self.answer = None
        with self.assertRaisesRegex(AssertionError, "waiting for image response"):
            _verify_word_image(self.window, image_timeout_ms=180)
        self.assertEqual(len(self.calls), 1)
        late = self.calls[0][1]
        QTimer.singleShot(20, lambda: late([True, 40, 30]))
        self.answer = [True, 40, 30]
        _verify_word_image(self.window)
        self.assertEqual(len(self.calls), 2)
