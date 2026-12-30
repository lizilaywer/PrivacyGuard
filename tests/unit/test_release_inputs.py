# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Build kit self-containment, portable privacy and reproducibility checks."""

from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.create_windows_buildkit import ROOT_FILES, collect_files
from scripts.release_inventory import REQUIRED_CHECKS, build_inventory, private_input, runtime_assets, verify_smoke_result


class ReleaseInputs(TestCase):
    def test_both_packages_must_pass_every_gui_and_export_check(self):
        self.assertGreaterEqual(len(REQUIRED_CHECKS), 18)
        self.assertIn("scanned_keyword_wrap_confirmation", REQUIRED_CHECKS)
        self.assertIn("sideways_scan_and_export", REQUIRED_CHECKS)
        self.assertIn("watermark_prompt_undo_and_export", REQUIRED_CHECKS)
        self.assertIn("watermark_reread_preview_and_export", REQUIRED_CHECKS)
        self.assertIn("ink_review_and_vector_export", REQUIRED_CHECKS)
        self.assertIn("verified_source_covers", REQUIRED_CHECKS)
        self.assertIn("word_preview_lazy_reopen", REQUIRED_CHECKS)
        report = dict(status="ok", version="12", checks=dict.fromkeys(REQUIRED_CHECKS, True))
        verify_smoke_result(report, "12")
        for key in REQUIRED_CHECKS:
            with self.subTest(key=key):
                missing = dict(report["checks"])
                del missing[key]
                with self.assertRaisesRegex(RuntimeError, key):
                    verify_smoke_result(dict(report, checks=missing), "12")
                missing[key] = 1
                with self.assertRaisesRegex(RuntimeError, key):
                    verify_smoke_result(dict(report, checks=missing), "12")
        for version, code in (("11", 0), ("12", 1)):
            with self.assertRaises(RuntimeError):
                verify_smoke_result(report, version, code)

    def test_failure_diagnostics_do_not_echo_input_or_unknown_check_names(self):
        report = dict(status="failed", error="AssertionError: Word preview self-test failed: page not ready")
        with self.assertRaisesRegex(RuntimeError, "Word preview: page not ready"):
            verify_smoke_result(report, "12", 1)
        report.update(error="RuleBudgetError: 规则处理进程未就绪，文件未导出。")
        with self.assertRaisesRegex(RuntimeError, "regex worker handshake"):
            verify_smoke_result(report, "12", 1)
        report.update(error="private-file.docx", checks={"private-path": False})
        with self.assertRaises(RuntimeError) as failure:
            verify_smoke_result(report, "12", 1)
        self.assertNotIn("private", str(failure.exception))

    def test_kit_has_its_license_and_checkers(self):
        for name in (
            "NOTICE",
            "LICENSE",
            "tests/integration/test_pdf_navigation_gui.py",
            "tests/integration/test_watermark_gui.py",
            "scripts/license_headers.py",
            "scripts/release_inventory.py",
            "scripts/check_architecture.py",
            "scripts/architecture_limits.json",
            "scripts/check_progress.py",
            "assets/logo/macos/AppIcon.icns",
            "assets/logo/windows/app_icon.ico",
            "packaging/macos/scripts/check_macos_bundle.py",
        ):
            self.assertIn(name, ROOT_FILES)
            self.assertTrue((Path(__file__).resolve().parents[2] / name).is_file())

    def test_local_runtime_files_do_not_go_in_build_inputs(self):
        for name in (
            "draft.pgdraft.json",
            "word.pgreview.json",
            "app.log.2",
            "temp.pdfsnap",
            "config.json.invalid",
            "config.json.bak",
            "document.DOCX",
            "statement.PDF",
            "private.env.bak",
            "pgundo_001.bin",
            ".env",
            "secret.key",
        ):
            with self.subTest(name=name):
                self.assertTrue(private_input(Path(name)))
        self.assertFalse(private_input(Path("config.json.template")))

    def test_kit_filters_local_images_and_notes_without_git(self):
        project = Path(__file__).resolve().parents[2]
        required = set(ROOT_FILES)
        required.update(Path(path).relative_to(project).as_posix() for path, _ in runtime_assets(project))
        required.update(("tests/unit/test_case.py", "privacyguard/app.py",
                         "packaging/windows/scripts/build_portable.py",
                         "packaging/windows/config/PrivacyGuard_windows.spec"))
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in required | {"assets/notes.png", "assets/showcase/screen.jpg",
                                    "packaging/windows/scripts/local.txt", "packaging/windows/assets/scan.png"}:
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("ok", encoding="utf-8")
            self.assertEqual({path.relative_to(root).as_posix() for path in collect_files(root)}, required)
            for folder in ("assets", "packaging/windows"):
                draft = root / folder / "private-case.pgdraft.json"
                draft.write_bytes(b"local")
                with self.assertRaises(ValueError) as error:
                    collect_files(root)
                self.assertNotIn(draft.name, str(error.exception))
                draft.unlink()

    def test_only_pristine_default_template_is_allowed(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "docx/templates/default.docx"
            path.parent.mkdir(parents=True)
            original = distribution("python-docx").locate_file("docx/templates/default.docx")
            path.write_bytes(original.read_bytes())
            self.assertTrue(private_input(path))
            self.assertFalse(private_input(path, bundle_resources=Path(tmp)))
            raw = path.read_bytes()
            path.write_bytes(b"!" + raw[1:])
            self.assertTrue(private_input(path, bundle_resources=Path(tmp)))

    def test_only_wheel_certificate_bundle_can_ship(self):
        from importlib.metadata import PackageNotFoundError

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "certifi/cacert.pem"
            path.parent.mkdir()
            path.write_bytes(b"unverified")
            self.assertTrue(private_input(path, bundle_resources=root))
            try:
                original = distribution("certifi").locate_file("certifi/cacert.pem")
            except PackageNotFoundError:
                return
            path.write_bytes(original.read_bytes())
            self.assertTrue(private_input(path))
            self.assertFalse(private_input(path, bundle_resources=root))
            self.assertTrue(private_input(path, bundle_resources=root.parent))
            other = path.with_name("private.pem")
            other.write_bytes(path.read_bytes())
            self.assertTrue(private_input(other, bundle_resources=root))
            path.write_bytes(b"!" + path.read_bytes()[1:])
            self.assertTrue(private_input(path, bundle_resources=root))

    def test_runtime_resources_include_controls_without_website_or_marketing(self):
        root = Path(__file__).resolve().parents[2]
        names = {(Path(dest) / Path(path).name).as_posix() for path, dest in runtime_assets(root)}
        for expected in (
            "assets/js/word_preview_interactive.js",
            "assets/icons/undo.svg",
            "assets/donate_qrcode.png",
            "assets/wx_qrcode.png",
            "assets/branding/v38/privacyguard_logo_mark.svg",
            "assets/logo/export/256/logo_default_256.png",
        ):
            self.assertIn(expected, names)
        self.assertFalse(any("showcase" in s or "marketing" in s or s.endswith(".py") for s in names))
        for spec in ("macos/config/PrivacyGuard.spec", "windows/config/PrivacyGuard_windows.spec"):
            self.assertIn("*runtime_assets(project_root)", (root / "packaging" / spec).read_text(encoding="utf8"))

    def test_packaging_inventory_has_no_paths_or_private_sources(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "requirements.txt").write_text("pillow==0.0.1\n", encoding="utf-8")
            (root / "requirements-dev.txt").write_text("package-not-installed-for-pg==1\n", encoding="utf-8")
            report = build_inventory(root)
            self.assertNotIn(str(root), str(report))
            self.assertIn("python", report)
            self.assertEqual(report["mismatches"], ["pillow", "package-not-installed-for-pg"])
