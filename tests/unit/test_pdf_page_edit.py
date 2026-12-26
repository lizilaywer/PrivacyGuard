# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Structural editing is one transaction even after partial native changes."""

from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.pdf_page_edit import PageEdit, confirm_access
from privacyguard.utils import pdf_workspace


def sample(*, encrypted=False, opening="open-test"):
    with fitz.open() as doc:
        for i in range(4):
            doc.new_page(width=320, height=450).insert_text((20, 60), f"PAGE-{i}")
        doc.set_toc([[1, "First", 1], [1, "Last", 4]])
        options = (
            dict(
                encryption=fitz.PDF_ENCRYPT_AES_256,
                owner_pw="edit-test",
                user_pw=opening,
                permissions=fitz.PDF_PERM_PRINT,
            )
            if encrypted
            else {}
        )
        data = doc.tobytes(**options)
    src = fitz.open(stream=data, filetype="pdf")
    if encrypted:
        assert src.authenticate("edit-test")
    pages = {i: {"manual": [], "ocr": []} for i in range(4)}
    pages[3]["manual"].append({"rect": QRectF(10, 25, 90, 40), "replace_text": "X"})
    return SimpleNamespace(
        doc=src,
        _pdf_auth_password="edit-test" if encrypted else "",
        _source_had_password=bool(encrypted and opening),
        _document_generation=4,
        current_page=3,
        grid_selected_pages={0, 3},
        _ocr_processed_pages={0, 3},
        page_data=pages,
        _pdf_modified=False,
        _undo_stack=[dict(pdf_bytes=data, page_count=4, _layout_generation=4)],
    )


def signature(window):
    return (
        tuple((p.get_text(), p.rotation) for p in window.doc),
        window.doc.get_toc(),
        repr(window.page_data),
        window.current_page,
        window._pdf_modified,
        set(window._ocr_processed_pages),
        set(window.grid_selected_pages),
    )


class PageEditTests(TestCase):
    def setUp(self):
        self.w = sample()
        self.addCleanup(lambda: self.w.doc.close())

    def test_exceptions_do_not_commit_partial_page_operations(self):
        w = self.w
        before = signature(w)
        for operation in ("delete", "insert", "rotate", "clip", "watermark"):
            with self.subTest(operation=operation), self.assertRaises(RuntimeError):
                with PageEdit(w) as edit:
                    if operation == "delete":
                        edit.doc.delete_page(1)
                    elif operation == "insert":
                        edit.doc.new_page(pno=1)
                    elif operation == "rotate":
                        edit.rotate([3], 90)
                    elif operation == "clip":
                        edit.doc[0].set_cropbox(fitz.Rect(0, 0, 40, 40))
                    else:
                        edit.doc[0].insert_text((10, 10), "TEXT")
                    raise RuntimeError("late failure")
            self.assertEqual(signature(w), before)

    def test_bookmarks_and_invalid_serialization_leave_the_live_document_untouched(self):
        w = self.w
        before = signature(w)
        with self.assertRaises(ValueError), PageEdit(w) as edit:
            edit.doc.new_page(pno=2)
            with patch.object(pdf_workspace, "remap_bookmarks", side_effect=ValueError("late failure")):
                edit.commit(insert_at=2, count=1)
        self.assertEqual(signature(w), before)
        for bad in (b"", b"not a PDF", w._undo_stack[-1]["pdf_bytes"]):
            with self.subTest(size=len(bad)), self.assertRaises((ValueError, RuntimeError, fitz.FileDataError)):
                with PageEdit(w) as edit:
                    edit.doc.delete_page(1)
                    with patch.object(edit.doc, "tobytes", return_value=bad):
                        edit.commit(deleted=[1])
            self.assertEqual(signature(w), before)

    def test_cancelled_generation_and_wrong_count_are_rejected(self):
        w = self.w
        before = signature(w)
        with self.assertRaises(ValueError), PageEdit(w) as edit:
            edit.doc.new_page()
            edit.commit()
        with self.assertRaises(ValueError), PageEdit(w) as edit:
            w._document_generation += 1
            edit.commit()
        self.assertEqual(signature(w), before)

    def test_single_immutable_revision_and_bulk_page_remapping(self):
        w = self.w
        with patch.object(w.doc, "tobytes", side_effect=AssertionError("duplicate serialization")):
            with PageEdit(w) as edit:
                edit.doc.new_page(pno=1)
                edit.doc.new_page(pno=2)
                edit.commit(insert_at=1, count=2)
        self.assertEqual(w.current_page, 5)
        self.assertEqual(w._ocr_processed_pages, {0, 5})
        self.assertEqual(w.grid_selected_pages, {0, 5})
        self.assertEqual(len(w.page_data[5]["manual"]), 1)
        self.assertIsNot(w.page_data[1]["manual"], w.page_data[2]["manual"])
        self.assertEqual(w.doc[5].get_text().strip(), "PAGE-3")
        with fitz.open(stream=edit.serialized, filetype="pdf") as check:
            self.assertEqual(len(check), 6)
            self.assertEqual(check[5].get_text(), w.doc[5].get_text())
        w._document_generation += 1
        with PageEdit(w) as smaller:
            smaller.doc.delete_page(3)
            smaller.doc.delete_page(0)
            smaller.commit(deleted=[0, 3])
        self.assertEqual(w._ocr_processed_pages, {3})
        self.assertEqual(w.current_page, 3)
        self.assertEqual(len(w.page_data[3]["manual"]), 1)

    def test_stale_or_spilled_snapshot_is_not_used_as_input(self):
        w = self.w
        w._undo_stack = [dict(_layout_generation=3, pdf_bytes=b"old", page_count=4)]
        with PageEdit(w) as edit:
            self.assertEqual(len(edit.doc), 4)
        w._undo_stack = [dict(_layout_generation=4, pdf_spill_path="unused", page_count=4)]
        with patch.object(Path, "read_bytes", side_effect=AssertionError("trusting a spill")):
            with PageEdit(w) as edit:
                self.assertEqual(len(edit.doc), 4)

    def test_failing_or_cancelling_permission_prompt_preserves_authorization_and_text(self):
        for opening in ("open-test", ""):
            with self.subTest(needs_password=bool(opening)):
                w = sample(encrypted=True, opening=opening)
                self.addCleanup(lambda w=w: w.doc.close())
                data = w._undo_stack[-1]["pdf_bytes"]
                with fitz.open(stream=data, filetype="pdf") as doc:
                    if opening:
                        self.assertTrue(doc.authenticate(opening))
                    self.assertFalse(doc.permissions & fitz.PDF_PERM_MODIFY)
                    for secret, expected in (("test-error", "invalid"), (opening, "restricted"), ("edit-test", "ok")):
                        self.assertEqual(confirm_access(doc, secret, fitz.PDF_PERM_MODIFY), expected)
                        self.assertEqual(bool(doc.permissions & fitz.PDF_PERM_MODIFY), expected == "ok")
                        self.assertEqual([p.get_text().strip() for p in doc], [f"PAGE-{i}" for i in range(4)])
                        self.assertEqual(doc.get_toc(), [[1, "First", 1], [1, "Last", 4]])

    def test_recovery_rejects_open_password_changes_and_restores_owner_only_access(self):
        for opening in ("open-test", ""):
            w = sample(encrypted=True, opening=opening)
            self.addCleanup(lambda w=w: w.doc.close())
            snap = dict(pdf_bytes=w._undo_stack[-1]["pdf_bytes"], page_data={}, page_count=4)
            doc, *_ = pdf_workspace.validate_restore(w, snap)
            with doc:
                self.assertTrue(doc.permissions & fitz.PDF_PERM_MODIFY)
                self.assertEqual(doc[3].get_text().strip(), "PAGE-3")
                self.assertEqual(doc.get_toc(), w.doc.get_toc())
            w._source_had_password = not w._source_had_password
            with self.assertRaises(ValueError):
                pdf_workspace.validate_restore(w, snap)
            self.assertEqual(w.doc[0].get_text().strip(), "PAGE-0")

    def test_protected_snapshots_require_edit_authorization_and_keep_password(self):
        w = sample(encrypted=True)
        self.addCleanup(lambda: w.doc.close())
        w._pdf_auth_password = "open-test"
        with self.assertRaises(ValueError), PageEdit(w):
            self.fail("read-only credential cannot edit")
        self.assertEqual(w.doc[0].get_text().strip(), "PAGE-0")
        w._pdf_auth_password = "edit-test"
        with PageEdit(w) as edit:
            edit.rotate([3], 90)
            edit.commit()
        self.assertEqual(w.doc[3].rotation, 90)
        self.assertEqual(w.doc.get_toc(), [[1, "First", 1], [1, "Last", 4]])
        self.assertEqual([p.get_text().strip() for p in w.doc], [f"PAGE-{i}" for i in range(4)])
        self.assertEqual(w.page_data[3]["manual"][0]["rect"], QRectF(385, 10, 40, 90))
        with fitz.open(stream=edit.serialized, filetype="pdf") as check:
            self.assertTrue(check.needs_pass)
            self.assertTrue(check.authenticate("open-test"))
            self.assertFalse(check.permissions & fitz.PDF_PERM_MODIFY)
            self.assertEqual([p.get_text().strip() for p in check], [f"PAGE-{i}" for i in range(4)])
            self.assertEqual(check.get_toc(), w.doc.get_toc())
