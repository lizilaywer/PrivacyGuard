# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Stage a structural edit off the visible document and install one complete revision."""

import copy
import logging

import fitz
from PyQt6.QtCore import QRectF

from . import pdf_workspace
from .helpers_pdf import (
    _hit_rect,
    shift_page_data_for_delete,
    shift_page_data_for_insert,
    shift_page_set_for_delete,
    shift_page_set_for_insert,
    transform_hit_rect_for_rotation,
)


def confirm_access(document, password, permission=0):
    """Keep a failed permission prompt from disturbing a live reader.

    A locked document has no readable state yet. For one that is already
    readable, verify the proposed credential on a disposable protected copy
    before changing the active document's authorization.
    """
    if not document.is_encrypted:
        raw = document.tobytes(encryption=fitz.PDF_ENCRYPT_KEEP)
        with fitz.open(stream=raw, filetype="pdf") as probe:
            if not probe.authenticate(password):
                return "invalid"
            if permission and not probe.permissions & permission:
                return "restricted"
    if not document.authenticate(password):
        return "invalid"
    if permission and not document.permissions & permission:
        return "restricted"
    return "ok"


class PageEdit:
    """A disposable document, with copy-on-write masks and an independent page map.

    Window contract: doc, page_data, current_page, grid_selected_pages,
    _ocr_processed_pages, _undo_stack and the existing bookmark state.
    Only the owning Qt thread may use an edit. An exception before commit must
    leave the live document, its page masks, draft and undo history intact.
    """

    def __init__(self, window):
        self.window = window
        self.original = window.doc
        self._needs_password = getattr(window, "_source_had_password", None)
        self.generation = getattr(window, "_document_generation", 0)
        self.pages = dict(window.page_data)
        self.checked = set(getattr(window, "_ocr_processed_pages", ()))
        self.selected = set(getattr(window, "grid_selected_pages", ()))
        self.current = window.current_page
        self.doc = None
        self.serialized = None

    def __enter__(self):
        stack = getattr(self.window, "_undo_stack", ())
        latest = stack[-1] if stack else {}
        raw = None
        if latest.get("_layout_generation") == self.generation and latest.get("page_count") == len(self.original):
            # Only reuse resident, immutable bytes. Never trust a spill file here.
            raw = latest.get("pdf_bytes")
        if not raw:
            raw = self.original.tobytes(encryption=fitz.PDF_ENCRYPT_KEEP)
        self.doc = self._open_copy(raw, len(self.original))
        return self

    def _open_copy(self, raw, total):
        candidate = fitz.open(stream=raw, filetype="pdf")
        try:
            secret = getattr(self.window, "_pdf_auth_password", "")
            # Query the password requirement only on a freshly opened copy.
            # Calling needs_pass on an authenticated PyMuPDF 1.27.1 document
            # can reset its reading state even when permissions appear intact.
            required = bool(candidate.needs_pass)
            if self._needs_password is None:
                self._needs_password = required
            if required != self._needs_password:
                raise ValueError("页面副本与原文的打开密码状态不一致")
            if required or (secret and not candidate.permissions & fitz.PDF_PERM_MODIFY):
                if not secret or not candidate.authenticate(secret):
                    raise ValueError("无法验证页面副本权限")
            if not candidate.permissions & fitz.PDF_PERM_MODIFY:
                raise ValueError("缺少编辑权限")
            if len(candidate) != total or candidate.is_repaired:
                raise ValueError("无法核对待编辑的页面副本")
        except Exception:
            candidate.close()
            raise
        return candidate

    def __exit__(self, *_):
        if self.doc is not None:
            self.doc.close()

    def rotate(self, indices, delta):
        for idx in sorted(indices):
            page = self.doc[idx]
            old_w, old_h = page.rect.width, page.rect.height
            expected = (page.rotation + delta) % 360
            page.set_rotation(expected)
            if page.rotation != expected:
                raise ValueError("旋转角度不符")
            entry = self.pages[idx] = copy.deepcopy(self.pages[idx])
            # The angle belongs to the display at the time of the scan.
            entry.pop("_direction", None)
            for decision in entry.get("_review", []):
                decision["stale"] = True
            for key in ("ocr", "manual", "_pending"):
                hits = entry.get(key, [])
                for i, item in enumerate(hits):
                    rect = _hit_rect(item)
                    if rect is None:
                        raise ValueError("无法核对遮罩位置")
                    new_rect = QRectF(
                        *transform_hit_rect_for_rotation(
                            rect.x(), rect.y(), rect.width(), rect.height(), old_w, old_h, delta
                        )
                    )
                    hits[i] = dict(item, rect=new_rect) if isinstance(item, dict) else new_rect
                    if isinstance(item, dict) and (item.get("replace_text") or "reading_turn" in item):
                        from .pdf_hits import reading_turn
                        hits[i]["reading_turn"] = (reading_turn(item) + delta) % 360

    def commit(self, *, insert_at=None, count=0, deleted=(), remap=False, verify=None, prune=False):
        """Validate the full result before replacing any live document state."""
        w = self.window
        if w.doc is not self.original or getattr(w, "_document_generation", 0) != self.generation or self.doc is None:
            raise ValueError("编辑期间文档已更换")
        total = len(self.doc)
        if total == 0 or total != len(self.original) + count - len(deleted):
            raise ValueError("编辑后的页数不符")
        if insert_at is not None:
            self.pages = shift_page_data_for_insert(self.pages, insert_at, count)
            self.checked = shift_page_set_for_insert(self.checked, insert_at, count)
            self.selected = shift_page_set_for_insert(self.selected, insert_at, count)
            if self.current >= insert_at:
                self.current += count
        elif deleted:
            self.pages = shift_page_data_for_delete(self.pages, deleted)
            self.checked = shift_page_set_for_delete(self.checked, deleted)
            self.selected.clear()
            self.current = min(total - 1, self.current - sum(i < self.current for i in deleted))
        if (
            set(self.pages) != set(range(total))
            or self.current not in self.pages
            or not self.checked.issubset(self.pages)
            or not self.selected.issubset(self.pages)
        ):
            raise ValueError("遮罩与页面无法对应")
        toc = None
        if remap or insert_at is not None or deleted:
            toc = pdf_workspace.remap_bookmarks(w, document=self.doc, insert_at=insert_at, count=count, deleted=deleted)
        # A private replacement stream may leave an unreachable original.
        options = {"garbage": 1} if prune else {}
        data = self.doc.tobytes(encryption=fitz.PDF_ENCRYPT_KEEP, **options)
        if not data:
            raise ValueError("无法保存编辑后的页面副本")
        # Use exactly the verified bytes which will seed undo and draft recovery.
        self.doc.close()
        self.doc = None
        self.doc = self._open_copy(data, total)
        if verify is not None:
            verify(self.doc)
            if w.doc is not self.original or getattr(w, "_document_generation", 0) != self.generation:
                raise ValueError("校验期间文档已更换")
        if toc is not None:
            previous = w.bookmark_panel.collect_toc()
            try:
                w.bookmark_panel.load_toc(toc[1])
            except Exception:
                w.bookmark_panel.load_toc(previous)
                raise
            w._toc_original, w._toc_effective, w.toc_edited = toc
        w.doc, self.doc = self.doc, None
        w.page_data = self.pages
        w._ocr_processed_pages = self.checked
        w.grid_selected_pages = self.selected
        w.current_page = self.current
        w._pdf_modified = True
        self.serialized = data
        try:
            self.original.close()
        except Exception as error:
            logging.getLogger(__name__).warning("关闭上一份页面副本失败: %s", type(error).__name__)
