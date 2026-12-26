# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Run the navigation integration suite with its own QApplication."""

import subprocess
import sys
import unittest


class TestPdfNavigation(unittest.TestCase):
    def test_qt_preview_navigation_in_isolated_process(self):
        # Give Chromium its own application lifetime in addition to a nonempty argv[0].
        result = subprocess.run([sys.executable, "-m", "unittest", "tests.integration.test_pdf_navigation_gui"],
                                capture_output=True, text=True, errors="replace", timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
