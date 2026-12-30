# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Negative tests for shared development rules, including running without Git."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.check_architecture import check, check_index, check_source, placement


class ArchitectureTest(unittest.TestCase):
    limits = {"files": {"large.py": 501}, "functions": {"part.py:Widget.open": 101},
              "entry": ["MainWindow", "MainWindow.open"], "root": ["main.py"],
              "samples": ["tests/samples/example.pdf"]}

    def errors(self, path, source):
        return list(check_source(path, source, self.limits))

    def test_actual_source_also_works_in_release_archive(self):
        self.assertEqual(list(check(Path(__file__).resolve().parents[2])), [])

    def test_new_or_growing_modules(self):
        self.assertFalse(self.errors("large.py", "#\n" * 501))
        self.assertTrue(self.errors("large.py", "#\n" * 502))
        self.assertTrue(self.errors("new.py", "#\n" * 501))

    def test_function_exception_is_scoped_to_file_and_class(self):
        source = "class Widget:\n    async def open(self):\n" + "        pass\n" * 100
        self.assertFalse(self.errors("part.py", source))
        self.assertTrue(self.errors("other.py", source))
        self.assertTrue(self.errors("part.py", source.replace("Widget", "Dialog")))
        self.assertTrue(self.errors("part.py", source + "        pass\n"))

    def test_no_more_business_logic_in_entrypoint(self):
        original = "class MainWindow:\n    def open(self): pass\n"
        self.assertFalse(self.errors("main.py", original))
        self.assertTrue(self.errors("main.py", original + "    def scan(self): pass"))
        self.assertTrue(self.errors("main.py", "if True:\n    async def scan(): pass"))
        self.assertTrue(self.errors("main.py", original.replace("open", "save")))

    def test_no_reverse_import(self):
        for code in ("from main import MainWindow", "def bad():\n    import main as app"):
            self.assertTrue(self.errors("shared.py", code))
        self.assertFalse(self.errors("shared.py", "from .main import helper"))

    def test_file_classes_and_private_names(self):
        good = ["main.py", "tests/samples/example.pdf", "assets/wx_qrcode.png",
                "scripts/check_architecture.py", "docs/current/HANDOFF.md"]
        self.assertEqual(list(placement(good, self.limits)), [])
        for path in ("new.py", "scratch.md", "docs/private.PDF", "tests/samples/private.docx",
                     "tmp/config.json", "config.json.invalid-1", "a/.env.dev", "test/a.pgdraft.json",
                     "releases/log.txt", "backups/file.py", "backups/.env.example", "work/a.pfx", "tmp/sample.zip",
                     "tmp/.pg-export-x", "tmp/p.log.2", "tmp/private.docm",
                     "tmp/doc.pgreview.json", "tmp/pgundo_42.bin"):
            with self.subTest(path=path):
                issues = list(placement([path], self.limits))
                self.assertEqual(len(issues), 1)
                self.assertNotIn(path, issues[0])

    def test_index_treats_changed_fixture_as_unreviewed(self):
        with TemporaryDirectory() as tmp, patch("subprocess.check_output") as git:
            self.assertTrue(list(check_index(Path(tmp), self.limits)))
            git.assert_not_called()
            (Path(tmp) / ".git").touch()
            sample = self.limits["samples"][0]
            git.side_effect = [sample.encode() + b"\0", b"changed"]
            limits = dict(self.limits, samples={sample: "not-the-current-digest"})
            self.assertIn("sample document changed", next(check_index(Path(tmp), limits)))
