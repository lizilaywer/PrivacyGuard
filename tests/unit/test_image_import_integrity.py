# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Importing an image must not publish an unredacted copy."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import fitz
from PIL import Image

from main import MainWindow
from privacyguard.workers.image_merge import ImageMergeWorker
from privacyguard.utils.temp_manager import TempFileManager, list_stale_temp_entries


class TestImageImportIntegrity(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.img = self.root / "photo.jpg"
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (500, 270), "red").save(self.img, exif=exif)

    def test_exif_oriented_both_paths(self):
        target = self.root / "temporary.pdf"
        ImageMergeWorker([str(self.img)], str(target)).run()
        with fitz.open(target) as doc:
            self.assertEqual(doc[0].rect, fitz.Rect(0, 0, 270, 500))
            MainWindow._insert_image_as_page_at(SimpleNamespace(doc=doc), str(self.img), 1)
            self.assertEqual(doc[1].rect, doc[0].rect)

    def test_no_silent_overwrite_or_extra_pdf(self):
        final = self.root / "merged_0000.pdf"
        final.write_bytes(b"existing")
        manager = TempFileManager()
        self.addCleanup(manager.cleanup)
        tmp = manager.create_temp_file(suffix=".pdf")
        ImageMergeWorker([str(self.img)], tmp).run()
        model = SimpleNamespace(_merge_generation=7, _set_info_bar_message=Mock(), temp_manager=manager,
                                _open_pdf_file=Mock())
        model._open_pdf_file.side_effect = lambda fname, **kw: setattr(model, "_image_source", fname) or True
        MainWindow._on_merge_finished(model, tmp, str(final), 7)
        model._open_pdf_file.assert_called_once_with(tmp, image_suggestion=str(final))
        self.assertTrue(Path(tmp).exists())
        self.assertEqual(final.read_bytes(), b"existing")
        self.assertEqual(list(self.root.glob("*.pdf")), [final])
        self.assertNotIn(tmp, list_stale_temp_entries())
        manager.cleanup()
        self.assertFalse(Path(tmp).exists())

    def test_cancel_stale_failure_and_failed_reopen_release_only_the_request(self):
        manager = TempFileManager()
        self.addCleanup(manager.cleanup)
        old = manager.create_temp_file(suffix=".pdf", content=b"KEEP")
        model = SimpleNamespace(_merge_generation=4, _set_info_bar_message=Mock(), temp_manager=manager,
                                _image_source=old, _open_pdf_file=Mock(return_value=None), _sync_ui_mode=Mock())
        for stage in ("cancel", "superseded", "failed", "invalid", "stale-error"):
            with self.subTest(stage=stage), patch("main.QMessageBox"):
                tmp = manager.create_temp_file(suffix=".pdf")
                if stage in ("failed", "stale-error"):
                    MainWindow._on_merge_error(model, "error", tmp, 4 if stage == "failed" else 3)
                else:
                    MainWindow._on_merge_finished(model, "" if stage == "cancel" else tmp, "export.pdf",
                                                  3 if stage == "superseded" else 4, reserved=tmp)
                self.assertFalse(Path(tmp).exists())
                self.assertEqual(Path(old).read_bytes(), b"KEEP")
                self.assertEqual(model._image_source, old)
        model._open_pdf_file.assert_called_once()

    def test_cleaner_inventory_skips_open_files_and_lists_rotations(self):
        manager = TempFileManager()
        self.addCleanup(manager.cleanup)
        current = manager.create_temp_file(suffix=".pdf")
        directory = manager.create_temp_dir()
        for name in ("app.log", "app.log.1", "app.log.2", "app.log.3", "unrelated.log.1"):
            (self.root / name).write_bytes(b"example")
        model = SimpleNamespace(_session_store=SimpleNamespace(base_dir=str(self.root / "sessions")),
                                _webengine_cache_dirs=lambda: [])
        model._app_log_files = lambda: MainWindow._app_log_files(model)
        with patch("main._resolve_log_dir", return_value=self.root), patch("main.TraceCleanDialog") as dlg:
            MainWindow._open_trace_clean_dialog(model)
        items = {it["key"]: it["paths"] for it in dlg.call_args.args[1]}
        self.assertFalse({current, directory}.intersection(items["temp"]))
        self.assertEqual({Path(s).name for s in items["logs"]},
                         {"app.log", "app.log.1", "app.log.2", "app.log.3"})
