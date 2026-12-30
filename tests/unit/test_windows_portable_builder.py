# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Cross-platform checks for Windows packaging gates, using synthetic PE headers."""

import hashlib
import importlib.util
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "pg_windows_builder", ROOT / "packaging/windows/scripts/build_portable.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


def write_pe(path, machine=0x8664):
    path.parent.mkdir(parents=True, exist_ok=True)
    header = bytearray(64)
    header[:2] = b"MZ"
    struct.pack_into("<I", header, 60, 64)
    path.write_bytes(header + b"PE\0\0" + struct.pack("<H", machine))


class TestBuildLocation(unittest.TestCase):
    def test_unrelated_existing_folder_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "dist/windows-portable/PrivacyGuard"
            folder.mkdir(parents=True)
            keep = folder / "keep.txt"
            keep.write_bytes(b"do not delete")
            with self.assertRaises(FileExistsError):
                builder.output_directory(root)
            self.assertEqual(keep.read_bytes(), b"do not delete")

    def test_long_path_is_only_extended_once(self):
        with patch.object(sys, "platform", "win32"), patch.object(builder.os.path, "abspath", side_effect=str):
            for prefix, target in [("C:\\", "\\\\?\\C:\\"), ("\\\\server\\share\\", "\\\\?\\UNC\\server\\share\\")]:
                suffix = "output" * 22
                path = builder.extended_directory(Path(prefix + suffix))
                self.assertEqual(str(path), target + suffix)
                self.assertEqual(builder.extended_directory(path), path)
            self.assertEqual(builder.extended_directory(Path("C:\\short")), Path("C:\\short"))


class TestWindowsPortableBuilder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = self.root / "PrivacyGuard"
        self.internal = self.app / "_internal"
        self.internal.mkdir(parents=True)
        write_pe(self.app / "PrivacyGuard.exe")
        for name in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"):
            write_pe(self.internal / name)
        (self.internal / "version.txt").write_text("40.2.5", encoding="utf-8")
        (self.internal / "config.json.template").write_text("{}", encoding="utf-8")
        js = self.internal / "assets/js/word_preview_interactive.js"
        js.parent.mkdir(parents=True)
        js.write_text("// synthetic", encoding="utf-8")
        for name in ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx",
                     "ch_ppocr_mobile_v2.0_cls_mobile.onnx"):
            (self.internal / name).write_bytes(b"synthetic model")
        for name in ("LICENSE", "NOTICE"):
            (self.app / name).write_text("license text", encoding="utf-8")
        self.qt = self.internal / "PyQt6/Qt6"
        for name in builder.QT_RUNTIME:
            path = self.qt / name
            if path.suffix in (".dll", ".exe"):
                write_pe(path)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"example")

    def test_complete_x64_bundle_passes(self):
        report = builder.validate_bundle(self.app, "40.2.5")
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["binary_count"], 4 + sum(p.endswith((".dll", ".exe")) for p in builder.QT_RUNTIME))

    def test_debug_pak_and_flat_plugins_cannot_replace_runtime_assets(self):
        (self.qt / "resources/qtwebengine_resources.pak").rename(self.qt / "resources/qtwebengine_resources.debug.pak")
        (self.qt / "plugins/platforms/qwindows.dll").rename(self.qt / "bin/qwindows.dll")
        (self.qt / "bin/opengl32sw.dll").write_bytes(b"")
        errors = builder.validate_bundle(self.app, "40.2.5")["errors"]
        self.assertIn("Missing Qt runtime: plugins/platforms/qwindows.dll", errors)
        self.assertIn("Missing Qt runtime: resources/qtwebengine_resources.pak", errors)
        self.assertIn("Missing Qt runtime: bin/opengl32sw.dll", errors)

    def test_rejects_missing_or_empty_license_files(self):
        (self.app / "NOTICE").unlink()
        (self.app / "LICENSE").write_text("")
        errors = builder.validate_bundle(self.app, "40.2.5")["errors"]
        self.assertIn("Missing license file: LICENSE", errors)
        self.assertIn("Missing license file: NOTICE", errors)

    def test_rejects_mixed_onnx_native_versions(self):
        source = self.root / "onnx-source"
        source.mkdir()
        bundle = self.internal / "onnxruntime" / "capi"
        bundle.mkdir(parents=True)
        names = ("onnxruntime.dll", "onnxruntime_providers_shared.dll", "onnxruntime_pybind11_state.pyd")
        for name in names:
            (source / name).write_bytes(name.encode("ascii"))
            (bundle / name).write_bytes(name.encode("ascii"))
        self.assertEqual(set(builder.verify_onnx_binaries(source, bundle)), set(names))
        (bundle / "onnxruntime_providers_shared.dll").write_bytes(b"native library from another version")
        with self.assertRaisesRegex(RuntimeError, "differ from the build interpreter"):
            builder.verify_onnx_binaries(source, bundle)

    def test_rejects_non_x64_dll(self):
        write_pe(self.internal / "bad.dll", 0x14C)
        self.assertTrue(any("Non-x64" in e for e in builder.validate_bundle(self.app, "40.2.5")["errors"]))

    def test_rejects_library_that_shadows_windows_icu(self):
        write_pe(self.internal / 'icuuc.dll')
        self.assertTrue(any('system ICU' in error for error in builder.validate_bundle(self.app, '40.2.5')['errors']))

    def test_rejects_truncated_pe(self):
        (self.app / "PrivacyGuard.exe").write_bytes(b"MZ")
        with self.assertRaises(ValueError):
            builder.pe_machine(self.app / "PrivacyGuard.exe")

    def test_rejects_wrong_version(self):
        self.assertIn("Embedded version.txt differs from source",
                      builder.validate_bundle(self.app, "0.0.0")["errors"])

    def test_rejects_private_config(self):
        (self.internal / "config.json").write_text("{}", encoding="utf-8")
        self.assertTrue(any("Private runtime data" in e
                            for e in builder.validate_bundle(self.app, "40.2.5")["errors"]))
        dest = self.root / "never.zip"
        with self.assertRaisesRegex(ValueError, "Private runtime data"):
            builder.archive_bundle(self.app, dest)
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_suffix(".zip.sha256").exists())

    def test_skip_reparse_directories_before_reading_them_even_without_windows_privileges(self):
        from types import SimpleNamespace

        directory = self.internal / "linked"
        directory.mkdir()
        sample = directory / "sample.txt"
        sample.write_text("not part of this build")
        original = Path.lstat

        def simulated(path):
            self.assertNotEqual(path, sample)
            info = original(path)
            if path == directory:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
            return info

        dest = self.root / "never.zip"
        with patch.object(Path, "lstat", simulated):
            self.assertTrue(any("reparse" in e
                                for e in builder.validate_bundle(self.app, "40.2.5")["errors"]))
            with self.assertRaisesRegex(ValueError, "reparse"):
                builder.archive_bundle(self.app, dest)
        self.assertFalse(dest.exists())
        self.assertEqual(list(self.root.glob("pg_windows_*")), [])
        self.assertTrue(sample.is_file())

    def test_rejects_empty_model(self):
        (self.internal / "PP-OCRv6_det_small.onnx").write_bytes(b"")
        self.assertTrue(any("Missing offline model" in e
                            for e in builder.validate_bundle(self.app, "40.2.5")["errors"]))

    def test_rejects_missing_runtime(self):
        (self.internal / "msvcp140.dll").unlink()
        self.assertTrue(any("Missing portable VC++" in e
                            for e in builder.validate_bundle(self.app, "40.2.5")["errors"]))

    def test_archive_keeps_internal_and_hidden_files_and_correct_hash(self):
        (self.internal / ".resource").write_bytes(b"hidden")
        omit = ("numpy/core/__pycache__/module.pyc", "example.dist-info/direct_url.json",
                "numpy/typing/tests/sample.py", "shapely/tests/fixture.csv")
        keep = ("numpy/core/__init__.py", "example.dist-info/METADATA", "assets/tests/example.js")
        for name in omit + keep:
            asset = self.internal / name
            asset.parent.mkdir(exist_ok=True, parents=True)
            asset.write_bytes(b"vendor")
        dest = self.root / "release.zip"
        builder.archive_bundle(self.app, dest)
        with zipfile.ZipFile(dest) as archive:
            self.assertIn("PrivacyGuard/_internal/.resource", archive.namelist())
            for name in omit:
                self.assertNotIn("PrivacyGuard/_internal/" + name, archive.namelist())
                self.assertTrue((self.internal / name).exists())
            for name in keep:
                self.assertIn("PrivacyGuard/_internal/" + name, archive.namelist())
            self.assertIsNone(archive.testzip())
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        self.assertEqual(dest.with_suffix(".zip.sha256").read_text().split()[0], digest)

    def test_archive_is_checked_in_fresh_folder_before_publication(self):
        dest = self.root / "release.zip"
        copies = []

        def check(unpacked):
            copies.append(unpacked)
            self.assertFalse(dest.exists())
            self.assertNotEqual(self.app, unpacked)
            self.assertIn("便携 验证", str(unpacked))
            self.assertEqual(builder.validate_bundle(unpacked, "40.2.5")["errors"], [])

        builder.archive_bundle(self.app, dest, verify_unpacked=check)
        self.assertEqual(len(copies), 1)
        self.assertFalse(copies[0].exists())
        self.assertTrue(dest.exists())

    def test_failed_unpack_check_leaves_no_zip_or_hash(self):
        dest = self.root / "release.zip"

        def fail(unpacked):
            self.assertTrue((unpacked / "PrivacyGuard.exe").is_file())
            raise RuntimeError("Simulated first startup failure")

        with self.assertRaisesRegex(RuntimeError, "startup failure"):
            builder.archive_bundle(self.app, dest, verify_unpacked=fail)
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_suffix(".zip.sha256").exists())
        self.assertFalse(list(self.root.glob("pg_windows_*")))
        self.assertTrue((self.app / "PrivacyGuard.exe").is_file())

    def test_transient_dll_lock_is_retried_before_publication(self):
        output = self.root / "portable.zip"
        cleanup = builder.shutil.rmtree
        failures = [32, 5]
        def occupied(folder):
            self.assertFalse(output.exists())
            if failures:
                error = PermissionError("synthetic")
                error.winerror = failures.pop()
                raise error
            cleanup(folder)
        with patch.object(builder.shutil, "rmtree", side_effect=occupied), patch.object(builder.time, "sleep") as nap:
            builder.archive_bundle(self.app, output, verify_unpacked=lambda _folder: None)
        self.assertTrue(output.exists())
        self.assertEqual(nap.call_count, 2)

    def test_persistent_lock_blocks_publication_without_an_unbounded_wait(self):
        output = self.root / "portable.zip"
        error = PermissionError("synthetic")
        error.winerror = 5
        with (patch.object(builder.tempfile, "gettempdir", return_value=str(self.root)),
              patch.object(builder.shutil, "rmtree", side_effect=error),
              patch.object(builder.time, "sleep") as nap, self.assertRaises(PermissionError)):
            builder.archive_bundle(self.app, output, verify_unpacked=lambda _folder: None)
        self.assertFalse(output.exists())
        self.assertFalse(output.with_suffix(".zip.sha256").exists())
        self.assertFalse(list(self.root.glob("pg_windows_*")))
        self.assertEqual(nap.call_count, 6)
        self.assertLess(sum(c.args[0] for c in nap.call_args_list), 4)

    def test_replaced_verification_directory_is_never_removed(self):
        with (patch.object(builder.tempfile, "gettempdir", return_value=str(self.root)),
              self.assertRaisesRegex(RuntimeError, "directory changed")):
            with builder.verification_workspace("pg-zip-") as directory:
                folder = Path(directory)
                folder.rename(self.root / "previous")
                folder.mkdir()
                (folder / "other.txt").write_bytes(b"KEEP")
        self.assertEqual((folder / "other.txt").read_bytes(), b"KEEP")

    def test_frozen_check_isolates_python_user_and_working_directory(self):
        env = {"PYTHONPATH": "build-tree", "VIRTUAL_ENV": "build-tree", "APPDATA": "developer",
               "QT_PLUGIN_PATH": "build-tree", "PATH": "build-tree"}
        with patch.object(builder.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "before recording"):
                builder.verify_frozen_startup(self.app / "PrivacyGuard.exe", "40.2.5", env, platform="windows")
            cmd = run.call_args
            test_env = cmd.kwargs["env"]
            self.assertEqual(cmd.kwargs["cwd"], Path(test_env["APPDATA"]))
            self.assertEqual(test_env["TEMP"], test_env["USERPROFILE"])
            self.assertNotIn("build-tree", test_env["PATH"])
            self.assertNotIn("PYTHONPATH", test_env)
            self.assertNotIn("QT_PLUGIN_PATH", test_env)
            self.assertEqual(env["APPDATA"], "developer")

    def test_incomplete_frozen_report_is_rejected_even_on_zero_exit(self):
        def empty_check(_args, *, cwd, **_options):
            (cwd / "result.json").write_text('{"status":"ok","version":"40.2.5","checks":{}}', encoding="utf8")
            return builder.subprocess.CompletedProcess(_args, 0)

        with patch.object(builder.subprocess, "run", side_effect=empty_check):
            with self.assertRaisesRegex(RuntimeError, "self-test failed"):
                builder.verify_frozen_startup(self.app / "PrivacyGuard.exe", "40.2.5", {}, platform="offscreen")

    def test_archive_does_not_overwrite_release(self):
        dest = self.root / "release.zip"
        dest.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            builder.archive_bundle(self.app, dest)
        self.assertEqual(dest.read_bytes(), b"existing")

    @unittest.skipIf(sys.platform == "win32", "Symlink creation may require Windows elevation")
    def test_symlink_is_rejected_without_publishing_archive(self):
        (self.app / "linked").symlink_to(self.internal, target_is_directory=True)
        self.assertTrue(any("Unexpected symlink" in e
                            for e in builder.validate_bundle(self.app, "40.2.5")["errors"]))
        dest = self.root / "release.zip"
        with self.assertRaises(ValueError):
            builder.archive_bundle(self.app, dest)
        self.assertFalse(dest.exists())
        self.assertEqual(list(self.root.glob("pg_windows_*")), [])

    def test_non_windows_fails_before_running_tools(self):
        with patch.object(builder.sys, "platform", "darwin"), patch.object(builder.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "native Windows"):
                builder.build()
            run.assert_not_called()
