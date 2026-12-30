# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Developer status must not trust old documentation or an enclosing repository."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import check_progress


class DeveloperEntrypoints(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "version.txt").write_text("7.3.1\n", encoding="utf-8")
        (self.root / "main.py").write_text('VERSION = "obsolete"\n', encoding="utf-8")
        for folder in ("privacyguard", "backups", "venv_win"):
            (self.root / folder).mkdir()
            (self.root / folder / "example.py").touch()
        self.status = self.root / "docs/current/STATUS.md"
        self.status.parent.mkdir(parents=True)
        self.status.write_text("# Status\n## Current\nActive\n## Older\nOld\n", encoding="utf-8")

    def report(self):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = check_progress.main(self.root)
        return status, out.getvalue(), err.getvalue()

    def test_version_module_scope_and_private_paths(self):
        (self.root / ".git").touch()  # Git worktree pointer
        with patch.object(subprocess, "check_output", side_effect=(
            "topic", "1234567", "?? private.pdf", "v1\n",
        )):
            status, out, err = self.report()
        self.assertEqual(status, 0, err)
        for value in ("7.3.1", "Active", "topic", "1234567", "有未提交改动", "包含 1 个"):
            self.assertIn(value, out)
        for value in ("obsolete", "Older", "private.pdf"):
            self.assertNotIn(value, out)

    def test_archive_cannot_report_clean_status_of_parent(self):
        with patch.object(subprocess, "check_output") as git:
            code, out, err = self.report()
        git.assert_not_called()
        self.assertNotEqual(code, 0)
        self.assertIn("Git", err)
        self.assertNotIn("工作区干净", out)

    def test_failed_git_query_does_not_imply_clean(self):
        (self.root / ".git").mkdir()
        with patch.object(subprocess, "check_output", side_effect=(
            "topic", "1234567", subprocess.CalledProcessError(1, "git status"),
        )):
            code, out, err = self.report()
        self.assertNotEqual(code, 0)
        self.assertIn("git status", err)
        self.assertNotIn("工作区干净", out)

    def test_missing_status_entry_reports_failure(self):
        self.status.write_text("# Status\n", encoding="utf-8")
        code, _, err = self.report()
        self.assertNotEqual(code, 0)
        self.assertIn("STATUS.md", err)
