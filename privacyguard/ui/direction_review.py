# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Preview the current source on the GUI thread, commit an explicit turn via PageEdit."""
import math

import fitz
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QDialog, QMessageBox

from .dialogs.direction_review_dialog import DirectionReviewDialog
from privacyguard.utils.pdf_hits import rect_of
from privacyguard.utils.pdf_page_edit import PageEdit
from privacyguard.utils.scan_state import direction_pages, document_busy


def preview(page, entry):
    bounds = page.rect
    side = max(bounds.width, bounds.height)
    if not math.isfinite(side) or side <= 0:
        return QPixmap()
    zoom = min(2., 1250 / side)
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csRGB,
                          alpha=False, annots=False)
    image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
    painter = QPainter(image)
    try:
        for source in ("ocr", "manual", "_pending"):
            color = "#d97706" if source == "_pending" else "#05845b"
            pen = QPen(QColor(color), 3)
            if source == "_pending":
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            for item in entry.get(source, ()):
                rect = rect_of(item)
                painter.drawRect(QRectF(rect.x()*zoom-pix.x, rect.y()*zoom-pix.y,
                                        rect.width()*zoom, rect.height()*zoom))
    finally:
        painter.end()
    return QPixmap.fromImage(image)


def open_direction_review(window):
    doc = window.doc
    pages = direction_pages(window.page_data) if doc is not None else {}
    if not pages or document_busy(window):
        return
    generation = window._document_generation

    def current():
        return (doc is window.doc and generation == window._document_generation
                and not getattr(window, "_closing", False) and not document_busy(window))

    def render(index):
        if not current():
            return QPixmap()
        return preview(doc[index], window.page_data[index])

    dialog = DirectionReviewDialog(window, pages, render)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted or not current():
            return
        changes = dict(dialog.changes)
        locate = dialog.locate
    finally:
        dialog.deleteLater()
    if locate is not None:
        window.review_locate({"source": "status", "page": locate, "_generation": generation})
        return
    if (not changes or not set(changes) <= pages.keys()
            or any(delta not in (-90, -180, -270) for delta in changes.values())
            or window._structural_ops_locked_by_scan() or not current()):
        return
    try:
        revision = getattr(window, "_source_revision", None)
        if revision is not None:
            revision.verify()
        with PageEdit(window) as edit:
            for page, delta in changes.items():
                edit.rotate([page], delta)
            edit.current = next(iter(changes))
            edit.commit()
    except Exception:
        QMessageBox.warning(window, "旋转失败", "本次旋转未完成，原页面和已有遮罩已保留。")
        return
    for index in changes:
        window._invalidate_grid_cache(index)
        window._grid_page_aspects.pop(index, None)
    window._search_ocr_cache.clear()
    window.btn_save.setEnabled(True)
    window._capture_undo_state(structural=True, prepared=edit.serialized)
    if window.page_view_mode:
        window._relayout_page_grid()
    else:
        window.render_view()
    window.refresh_review()
    window._set_info_bar_message(f"已旋转 {len(changes)} 页，遮罩已跟随。请检查位置，必要时重新扫描。")
