# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""临时副本的所有权、转换失败、跨入口关键词一致性。"""
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from docx import Document

from privacyguard.ui import word_open
from privacyguard.utils.doc_converter import convert_doc_to_docx
from privacyguard.utils.document_source import SourceRevision, WorkingRevision
from privacyguard.utils.exceptions import ConversionError
from privacyguard.utils.export_transaction import AtomicExport, ExportValidationError, save_verified_docx
from privacyguard.utils.helpers_bookmark import redact_toc_titles
from privacyguard.utils.helpers_word_preview import word_match_resolver
from privacyguard.utils.literal_keywords import configured_keywords, keyword_choice
from privacyguard.utils.temp_manager import TempFileManager
from privacyguard.utils.word_parts import build_word_data, apply_word_data
from privacyguard.workers.word_worker import WordWorker
from privacyguard.workers.batch_replace_worker import WordBatchReplaceWorker


class WorkingCopySafety(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="example-")
        self.addCleanup(home.cleanup)
        self.root = Path(home.name)
        scope = patch("tempfile.tempdir", str(self.root))
        scope.start()
        self.addCleanup(scope.stop)
        self.manager = TempFileManager()
        self.addCleanup(self.manager.cleanup)
        self.src = self.root / "input.doc"
        self.src.write_bytes(b"SYNTHETIC")

    def test_owned_directory_identity_and_locked_retry(self):
        folder = self.manager.create_temp_dir()
        with patch("shutil.rmtree", side_effect=PermissionError()):
            self.assertFalse(self.manager.release_dir(folder))
        self.assertTrue(self.manager.release_dir(folder))
        self.assertFalse(self.manager.release_dir(str(self.root)))
        self.assertTrue(self.src.is_file())

    def test_replaced_files_or_directories_never_deleted(self):
        for is_dir in (True, False):
            owned = self.manager.create_temp_dir() if is_dir else self.manager.create_temp_file()
            path = Path(owned)
            path.rename(path.with_suffix(".before"))
            if is_dir:
                path.mkdir()
                self.assertFalse(self.manager.release_dir(owned))
            else:
                path.write_bytes(b"REPLACED")
                self.assertFalse(self.manager.release_file(owned))
            self.manager.cleanup()
            self.assertTrue(path.exists())

    def test_candidate_replaced_during_validation_preserves_both_user_files(self):
        output = self.root / "target.pdf"
        output.write_bytes(b"OLD")
        with self.assertRaises(ExportValidationError):
            with AtomicExport(output, self.src) as tx:
                tx.path.write_bytes(b"sample")
                candidate = tx.path
                candidate.rename(self.root / "before")
                candidate.write_bytes(b"EXTERNAL")
                tx.commit()
        self.assertEqual(candidate.read_bytes(), b"EXTERNAL")
        self.assertEqual(output.read_bytes(), b"OLD")

    def test_word_writer_checks_the_empty_reservation_before_writing(self):
        output = self.root / "target.docx"
        output.write_bytes(b"ORIGINAL")
        reserve = AtomicExport.__enter__
        def occupied(transaction):
            reserve(transaction)
            transaction.path.rename(self.root / "reserved")
            transaction.path.write_bytes(b"OTHER")
            return transaction
        with patch.object(AtomicExport, "__enter__", occupied), self.assertRaises(ExportValidationError):
            save_verified_docx(Document(), output, self.src)
        self.assertEqual(next(self.root.glob(".pg-export-*.docx")).read_bytes(), b"OTHER")
        self.assertEqual(output.read_bytes(), b"ORIGINAL")

    def test_failure_removes_own_copy_and_honors_caller_workspace(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "example")):
            with self.assertRaises(ConversionError):
                convert_doc_to_docx(self.src)
            self.assertEqual(list(self.root.iterdir()), [self.src])
            caller = self.root / "caller"
            caller.mkdir()
            with self.assertRaises(ConversionError):
                convert_doc_to_docx(self.src, temp_dir=caller)
        self.assertTrue(caller.is_dir())
        self.assertEqual(self.src.read_bytes(), b"SYNTHETIC")

    def test_bad_converted_document_does_not_drop_old_window_or_keep_original(self):
        previous = self.manager.create_temp_dir()
        window = SimpleNamespace(temp_manager=self.manager, converted_temp_dir=previous,
                                 _cleanup_before_open=Mock(), _cleanup_temp_file=Mock())
        def partial(path, directory, method):
            candidate = Path(directory) / "source.docx"
            candidate.write_bytes(b"NOT DOCX")
            return str(candidate)
        with patch.object(word_open, "_convert", side_effect=partial), patch.object(word_open, "QMessageBox"):
            self.assertFalse(word_open.open_word(window, str(self.src), method="antiword"))
        window._cleanup_before_open.assert_not_called()
        window._cleanup_temp_file.assert_not_called()
        self.assertEqual(self.manager.temp_dirs, [previous])

    def test_decryption_cancel_releases_directory(self):
        window = SimpleNamespace(temp_manager=self.manager)
        with patch.object(word_open, "is_encrypted_docx", return_value=True), \
                patch.object(word_open, "_decrypt", return_value=(None, "")):
            self.assertFalse(word_open.open_word(window, str(self.src)))
        self.assertEqual(self.manager.temp_dirs, [])

    def test_failed_batch_conversion_is_released_before_error_decision(self):
        worker = WordBatchReplaceWorker([str(self.src)], [], "sample")
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("convert", 1)):
            with self.assertRaises(ConversionError):
                worker._process_single_file(str(self.src))
        self.assertFalse(worker._temps.temp_dirs)
        self.assertEqual(list(self.root.iterdir()), [self.src])

    def test_recheck_original_and_copy_after_converting(self):
        second = self.root / "working.docx"
        second.write_bytes(b"WORK")
        for target in (self.src, second):
            revision = WorkingRevision(SourceRevision.capture(self.src), SourceRevision.capture(second))
            revision.verify()
            target.write_bytes(target.read_bytes() + b"-CHANGED")
            with self.assertRaises(ExportValidationError):
                revision.verify()

    def test_duplicate_keyword_last_enabled_value_is_authoritative(self):
        for final in ("", "2026"):
            rows = [dict(find="2025年", replace=value) for value in ("earlier", final)]
            rows.append(dict(find="2025年", replace="disabled", enabled=False))
            text = "2025年"
            keywords = configured_keywords("", rows)
            self.assertEqual(keyword_choice([text], keywords), (final, False))
            self.assertEqual(redact_toc_titles([[1, text, 1]], rows)[0][1], final)
            doc = Document()
            doc.add_paragraph(text)
            data = build_word_data(doc)
            entry = next(item for item in data.values() if item["text"] == text)
            entry["ocr"] = WordWorker(doc, data, [], "", "DEFAULT", custom_keyword_rules=rows)._find_matches(text)
            preview, = word_match_resolver([], "DEFAULT", rows)(entry)
            self.assertEqual(preview["replacement"], final or "DEFAULT")
            apply_word_data(doc, data, [], "DEFAULT", rows)
            self.assertEqual(doc.paragraphs[0].text, preview["replacement"])
