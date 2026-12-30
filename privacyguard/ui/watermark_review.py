# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp40: fast, read-only first look followed by an explicitly authorized page edit."""

from copy import deepcopy
from time import perf_counter

import fitz
from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.pdf_page_edit import PageEdit
from privacyguard.utils.scan_state import document_busy
from privacyguard.utils.watermark import PROBE_BUDGET_MS, inspect_page, sample_pages


class _RetainedCredential(Exception):
    """A second reference kept a retired credential stream alive."""


class _Session:
    """No result for one PDF may be offered or installed on another revision."""

    def __init__(self, window):
        self.doc = window.doc
        self.number = getattr(window, "_document_generation", 0)
        self.revision = getattr(window, "_source_revision", None)

    def current(self, window):
        return (window.doc is self.doc and window.doc_type == "pdf"
                and not getattr(window, "_closing", False) and not self.doc.is_closed
                and getattr(window, "_document_generation", 0) == self.number
                and getattr(window, "_source_revision", None) is self.revision)

    def verify(self, window):
        if not self.current(window):
            raise InterruptedError
        if self.revision is not None:
            self.revision.verify()


def dismiss(window):
    probe = getattr(window, "_watermark_probe", None)
    if probe is not None:
        window._watermark_probe = None
        probe.stop()


def schedule(window):
    """Called after first render, authentication, baseline and the draft decision."""
    dismiss(window)
    if (getattr(window, "_image_source", None) or getattr(window, "_draft_unresolved", False)
            or document_busy(window) or getattr(window, "_closing", False)):
        return
    window._watermark_probe = _Probe(window)


class _Probe(QObject):
    """One small operation per event loop turn, never an OCR or background MuPDF thread."""

    def __init__(self, window):
        super().__init__(window)
        self.session = _Session(window)
        self.pages = iter(sample_pages(len(window.doc)))
        self.used_ms = 0.0
        self.banner = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.peek)
        self.timer.start(80)

    def stop(self):
        self.timer.stop()
        if self.banner is not None:
            self.banner.hide()
            self.banner.deleteLater()
        self.deleteLater()

    def available(self, window):
        return (getattr(window, "_watermark_probe", None) is self and self.session.current(window)
                and not document_busy(window) and window.isVisible()
                and not QApplication.activeModalWidget() and not QApplication.activePopupWidget())

    def peek(self):
        window = self.parent()
        if getattr(window, "_watermark_probe", None) is not self:
            return
        index = next(self.pages, None)
        if (index is None or not self.available(window) or self.used_ms >= PROBE_BUDGET_MS
                or QApplication.mouseButtons().value):
            dismiss(window)
            return
        start = perf_counter()
        try:
            doc = window.doc
            if index == 0 and (not doc.permissions & fitz.PDF_PERM_COPY or doc.get_sigflags() > 0):
                dismiss(window)
                return
            detected = inspect_page(doc[index], quick=True).count
        except Exception:
            # Uncertain permissions, signatures or structure: never offer a shortcut.
            dismiss(window)
            return
        self.used_ms += (perf_counter() - start) * 1000
        if not detected:
            self.timer.start(16)
            return
        from .panels.watermark_prompt import WatermarkPrompt
        self.banner = WatermarkPrompt(window.workbench_panel, index + 1)
        # Use the existing heading row. Avoid moving the toolbar or refitting
        # the PDF with a second render when the user is about to start work.
        layout = window.context_top_layout
        layout.insertWidget(layout.indexOf(window.btn_workbench_feedback), self.banner,
                            alignment=Qt.AlignmentFlag.AlignVCenter)
        self.banner.accept.clicked.connect(self.accept)
        self.banner.decline.clicked.connect(self.decline)
        self.banner.show()

    def accept(self):
        window = self.parent()
        if self.available(window):
            remove(window, approved=True)
        else:
            self.decline()

    def decline(self):
        window = self.parent()
        if getattr(window, "_watermark_probe", None) is self:
            dismiss(window)


def _scan(window, session, progress, manual):
    result = {}
    total = len(session.doc)
    for index in range(total):
        progress.advance(f"检查水印  {index + 1} / {total} 页", 300 * index // total)
        if not session.current(window):
            raise InterruptedError
        marks = inspect_page(session.doc[index], manual=manual)
        if marks.count or marks.uncertain:
            result[index] = marks
    session.verify(window)
    return result


def _confirm(window, pages):
    ready = [m for m in pages.values() if not m.uncertain]
    count = sum(m.count for m in ready)
    skipped = ("部分页面的页外或隐藏文字无法安全分离，将保留这些页面。\n"
               if len(ready) < len(pages) else "")
    signature = ("原文件可能有电子签名。编辑后的副本不能保留原签名效力。\n"
                 if window.doc.get_sigflags() > 0 else "")
    return QMessageBox.question(
        window, "确认去除水印",
        f"在 {len(ready)} 页发现 {count} 处疑似水印。是否去除可分离的水印？\n\n"
        f"{skipped}{signature}只修改工作副本，可撤销。请复核正文后另存。",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes


def _apply(window, session, pages, progress, manual):
    from privacyguard.utils.watermark_edit import fingerprint, remove_page_marks

    proofs, skipped = {}, []
    retired = set()
    count = 0
    progress.advance("正在准备工作副本…", 300, force=True)
    session.verify(window)
    with PageEdit(window) as edit:
        for n, (index, marks) in enumerate(pages.items()):
            progress.advance(f"核对第 {index+1} 页正文与水印", 310 + n * 450 // len(pages))
            if not session.current(window):
                raise InterruptedError
            if marks.uncertain:
                skipped.append(index + 1)
                continue
            page = edit.doc[index]
            removed = remove_page_marks(edit.doc, page, marks, manual=manual, retired=retired)
            if removed < marks.count:
                skipped.append(index + 1)
            if not removed:
                continue
            count += removed
            proofs[index] = fingerprint(page)
            edit.checked.discard(index)
            entry = edit.pages[index] = deepcopy(edit.pages[index])
            entry.pop("_direction", None)
            for item in entry.get("_review", ()):
                item["stale"] = True
        if not proofs:
            return None

        def verify(reopened):
            # PageEdit prunes unreachable objects with garbage=1 (no xref
            # renumbering). Even a non-displayed alias must not keep the old
            # credential stream accessible in the serialized working copy.
            if any(ref < reopened.xref_length() and reopened.xref_is_stream(ref) for ref in retired):
                raise _RetainedCredential
            for n, (index, expected) in enumerate(proofs.items()):
                progress.advance(f"重开核对第 {index + 1} 页", 780 + n * 210 // len(proofs))
                if fingerprint(reopened[index]) != expected:
                    raise ValueError("页面内容不一致")
            progress.advance("核验完成", 999, force=True)
            session.verify(window)

        progress.advance("正在校验工作副本…", 770, force=True)
        session.verify(window)
        edit.commit(verify=verify, prune=True)
        return edit.serialized, count, proofs.keys(), skipped


def _refresh(window, change):
    data, count, indices, skipped = change
    window._search_ocr_cache.clear()
    window._capture_undo_state(structural=True, prepared=data)
    window.btn_save.setEnabled(True)
    # cp69: invalidate thumbnails, including cached pages that are offscreen.
    for index in indices:
        window._invalidate_grid_cache(index)
    if window.page_view_mode:
        window._refresh_visible_grid_thumbs()
    else:
        window.render_view()
    window.refresh_review()
    note = f"已从 {len(indices)} 页中去除 {count} 处水印，可撤销。请复核正文和遮罩后导出。"
    if skipped:
        where = "、".join(map(str, skipped[:6])) + (" 等" if len(skipped) > 6 else "")
        note = f"请复核第 {where} 页，仍可能有水印、页外或隐藏文字。{note}"
    if (getattr(window, "_draft_pdf_bytes_pending", False)
            or getattr(window, "_draft_unresolved", False)):
        note += " 本次草稿未保存，请及时另存。"
    window._set_info_bar_message(note)


def remove(window, *, approved=False):
    """An opening-time Yes is the only confirmation. Manual removal gives a count first."""
    from .dialogs.watermark_progress import WatermarkProgress

    if window.doc is None or window.doc.is_closed or window.doc_type != "pdf":
        if not approved:
            QMessageBox.information(window, "提示", "请先打开 PDF 文件")
        return
    if getattr(window, "_closing", False):
        return
    if document_busy(window):
        if not approved:
            window._set_info_bar_message("文档正在处理，请稍候再检查水印。")
        return
    if getattr(window, "_extract_active", False) and any(window._extract_segments or ()):
        window._set_info_bar_message("提取中的片段会保留当前水印。请先保存并退出提取，再去水印。")
        return
    dismiss(window)
    session = _Session(window)
    window._watermark_running = True
    try:
        session.verify(window)
        if not window._ensure_edit_permission():
            return
        session.verify(window)
        with WatermarkProgress(window) as progress:
            pages = _scan(window, session, progress, not approved)
            if not pages:
                progress.pause()
                QMessageBox.information(
                    window, "未发现可处理的水印", "未识别到支持的文字水印或水印批注。\n"
                    "融入扫描图片、印章或复杂图形的水印无法直接分离，文档未修改。")
                return
            if all(m.uncertain for m in pages.values()):
                progress.pause()
                QMessageBox.warning(window, "未能去除",
                                    "发现疑似证号的页外或隐藏文字，无法安全分离。文档未修改，请核对原件。")
                return
            if not approved:
                progress.pause()
                if not _confirm(window, pages):
                    return
                progress.setValue(0)
            session.verify(window)
            change = _apply(window, session, pages, progress, not approved)
    except InterruptedError:
        if session.current(window):
            window._set_info_bar_message("已取消去水印，文档未修改。")
        return
    except ExportValidationError:
        QMessageBox.warning(window, "请重新打开文件", "原件已变化或无法访问，未应用去水印操作。")
        return
    except _RetainedCredential:
        QMessageBox.warning(window, "未能去除", "共享内容仍引用原水印，可能残留姓名或证号。文档未修改。")
        return
    except Exception:
        QMessageBox.warning(window, "未能去除", "无法完整核对水印和正文，已保留原页面与遮罩。")
        return
    finally:
        window._watermark_running = False
    if change is None:
        QMessageBox.warning(window, "未能去除", "水印与其他内容无法安全分离，本次未修改文档。")
        return
    try:
        _refresh(window, change)
    except Exception:
        QMessageBox.warning(window, "请检查当前页面", "工作副本已经修改，但界面或撤销记录未能完整刷新。请核对后再导出。")
