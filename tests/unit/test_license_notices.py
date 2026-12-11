# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""许可与署名守卫。

这些检查是防线的最后一层：版权声明、许可证原文、附加条款、界面署名和安装包里的
许可文件，任何一项缺失都会让回归与打包门禁失败。它们是有意这么严的，不要为了让
测试通过而削弱它们，缺什么补什么。
"""

import codecs
import contextlib
import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

from privacyguard.utils import license_notice as notice

ROOT = Path(__file__).resolve().parents[2]
# GPL 第 3 版官方英文原文（https://www.gnu.org/licenses/gpl-3.0.txt）的校验值
GPL_V3_SHA256 = "ede10d3e1a31faaae16c5e004d715ccb4bf50a86b4af5a8f5c0c0a93df96b2cb"


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestLicenseNotices(unittest.TestCase):
    def test_every_source_file_carries_the_notice(self):
        files = list(notice.iter_source_files(ROOT))
        missing = [str(path.relative_to(ROOT)) for path in files
                   if not notice.has_required_notice(path.read_bytes().decode("utf-8"))]
        self.assertEqual(
            missing, [],
            "这些文件缺版权声明；运行 python scripts/license_headers.py apply 可以补上")
        self.assertGreater(len(files), 150)

    def test_license_text_is_the_unmodified_gpl_v3(self):
        # 干净检出时 Git 可能把换行符转成 CRLF，所以按换行统一成 LF 之后的文字内容来比
        text = (ROOT / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(text).hexdigest(), GPL_V3_SHA256)

    def test_notice_states_the_additional_terms(self):
        text = _read("NOTICE")
        for expected in ("GNU General Public License", notice.LICENSE_SPDX, notice.COPYRIGHT_LINE,
                         "第 7 条", notice.REPO_URL, "PyMuPDF", "PyQt6",
                         "1. 署名必须保留", "2. 来源不得歪曲", "3. 名称、图标"):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_detector_rejects_missing_or_altered_notice(self):
        block = "\n".join("# " + line for line in notice.NOTICE_LINES)
        self.assertTrue(notice.has_required_notice("# -*- coding: utf-8 -*-\n" + block + "\n\nimport os\n"))
        relabeled = block.replace(notice.LICENSE_SPDX, "MIT")
        renamed = block.replace(notice.COPYRIGHT_HOLDER, "某某")
        too_low = "\n" * notice.NOTICE_SCAN_LINES + block
        for text in ("", "# SPDX-License-Identifier: GPL-3.0-only\n", "# " + notice.COPYRIGHT_LINE + "\n",
                     relabeled, renamed, too_low, "import os\n"):
            with self.subTest(text=text[:70]):
                self.assertFalse(notice.has_required_notice(text))

    def test_readmes_point_to_license_and_notice(self):
        for name in ("README.md", "README_EN.md"):
            with self.subTest(name=name):
                text = _read(name)
                self.assertIn("(LICENSE)", text)
                self.assertIn("(NOTICE)", text)
                self.assertIn(notice.COPYRIGHT_HOLDER, text)

    def test_package_metadata_declares_the_license(self):
        import privacyguard
        self.assertEqual(privacyguard.__license__, notice.LICENSE_SPDX)
        self.assertIn(notice.COPYRIGHT_LINE, _read("packaging/windows/config/version_info.txt"))
        self.assertIn('("LICENSE", "NOTICE", "README.md")',
                      _read("packaging/windows/scripts/build_portable.py"))
        checker = _read("packaging/macos/scripts/check_macos_bundle.py")
        self.assertIn('"Contents/Resources/LICENSE"', checker)
        self.assertIn('"Contents/Resources/NOTICE"', checker)
        spec = _read("packaging/macos/config/PrivacyGuard.spec")
        self.assertIn("'LICENSE'", spec)
        self.assertIn("'NOTICE'", spec)

    def test_home_page_keeps_the_attribution(self):
        text = _read("main.py")
        self.assertIn("idleSupportLicense", text)
        self.assertIn("NOTICE_URL", text)
        self.assertIn(notice.COPYRIGHT_HOLDER, text)


class TestHeaderTool(unittest.TestCase):
    def setUp(self):
        self.tool = _load("pg_license_headers", "scripts/license_headers.py")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for folder in ("privacyguard", "assets", "tests", "tests/__pycache__"):
            (self.root / folder).mkdir()
        self.main = b'#!/usr/bin/env python3\r\n# -*- coding: utf-8 -*-\r\nimport sys\r\n'
        self.theme = codecs.BOM_UTF8 + "# === 主题 ===\n".encode("utf-8")
        (self.root / "main.py").write_bytes(self.main)
        (self.root / "theme.py").write_bytes(self.theme)
        (self.root / "assets/page.js").write_bytes(b"<script>\nlet x = 1;\n")
        (self.root / "privacyguard/__init__.py").write_bytes('"""包说明。"""\r\n'.encode("utf-8"))
        (self.root / "tests/_diag_probe.py").write_bytes(b"import os\n")
        (self.root / "tests/__pycache__/x.py").write_bytes(b"x = 1\n")
        (self.root / "README.md").write_bytes(b"# readme\n")

    def test_check_lists_missing_files_and_leaves_them_alone(self):
        self.assertEqual(self.tool.process(self.root, False),
                         [Path("main.py"), Path("theme.py"), Path("assets/page.js"),
                          Path("privacyguard/__init__.py")])
        self.assertEqual((self.root / "main.py").read_bytes(), self.main)

    def test_apply_places_the_notice_after_the_leading_lines(self):
        self.assertEqual(self.tool.process(self.root, True), [])
        main = (self.root / "main.py").read_bytes()
        self.assertTrue(main.startswith(b'#!/usr/bin/env python3\r\n# -*- coding: utf-8 -*-\r\n# Copyright (C) 2026 '))
        self.assertTrue(main.endswith(b"\r\n\r\nimport sys\r\n"))
        compile(main, "main.py", "exec")
        theme = (self.root / "theme.py").read_bytes()
        self.assertTrue(theme.startswith(codecs.BOM_UTF8 + "# Copyright (C) 2026 ".encode("utf-8")))
        self.assertTrue(theme.endswith(b"\n\n" + "# === 主题 ===\n".encode("utf-8")))
        page = (self.root / "assets/page.js").read_text(encoding="utf-8")
        self.assertTrue(page.startswith("<script>\n/*\n * Copyright (C) 2026 "))
        self.assertIn(" */\n\nlet x = 1;\n", page)

    def test_apply_is_idempotent_and_skips_scratch_files(self):
        self.tool.process(self.root, True)
        before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        self.assertEqual(self.tool.process(self.root, True), [])
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()})
        self.assertEqual((self.root / "tests/_diag_probe.py").read_bytes(), b"import os\n")
        self.assertEqual((self.root / "tests/__pycache__/x.py").read_bytes(), b"x = 1\n")
        self.assertEqual((self.root / "README.md").read_bytes(), b"# readme\n")

    def test_messages_survive_a_console_that_cannot_show_chinese(self):
        # 英文版 Windows 的命令行默认编码（cp1252）写不出中文，CI 的 Windows 环境就是这样
        sink = io.BytesIO()
        stream = io.TextIOWrapper(sink, encoding="cp1252")
        with contextlib.redirect_stdout(stream):
            self.assertEqual(self.tool.process(self.root, True), [])
        stream.flush()
        output = sink.getvalue().decode("cp1252")
        stream.detach()
        self.assertIn("main.py", output)
        self.assertIn("\\u5df2\\u52a0\\u58f0\\u660e", output)  # “已加声明”的转义写法


if __name__ == "__main__":
    unittest.main()
