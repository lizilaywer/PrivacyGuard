# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Offline, synthetic-data smoke checks available in frozen builds."""

import json
import re
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


def synthetic_sparse_pdf(*, reference_missing=False, explicitly_free=False):
    """Object 12 is absent, but item 13 makes it part of the numeric range."""
    data = bytearray(b"%PDF-1.4\n")
    offsets = {}

    def add(number, value):
        offsets[number] = len(data)
        data.extend(f"{number} 0 obj\n".encode() + value + b"\nendobj\n")

    add(1, b"<< /Type /Catalog /Pages 2 0 R /Metadata 13 0 R >>")
    add(2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    contents = b"[5 0 R 12 0 R]" if reference_missing else b"5 0 R"
    add(3, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] "
           b"/Resources << /Font << /F1 4 0 R >> >> /Contents " + contents + b" >>")
    add(4, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    stream = b"BT /F1 12 Tf 20 350 Td (TEST_SECRET) Tj 0 -30 Td (KEEP_VISIBLE) Tj ET"
    add(5, b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    xml = b"<metadata>XML_TEST_CANARY</metadata>"
    add(13, b"<< /Type /Metadata /Subtype /XML /Length %d >>\nstream\n%s\nendstream" % (len(xml), xml))
    xref = len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for number in range(1, 6):
        data.extend(f"{offsets[number]:010d} 00000 n \n".encode())
    if explicitly_free:
        data.extend(b"6 7\n" + b"0000000000 00000 f \n" * 7)
    data.extend(f"13 1\n{offsets[13]:010d} 00000 n \ntrailer\n"
                f"<< /Size 14 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(data)


def _verify_preview_navigation(window):
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QNativeGestureEvent, QPointingDevice, QWheelEvent
    from PyQt6.QtWidgets import QApplication
    from privacyguard.utils.pdf_navigation import PdfNavigationPreferences

    window.pdf_navigation = PdfNavigationPreferences()
    window.zoom_level = 0.15
    window.render_view()
    app = QApplication.instance()
    app.processEvents()
    pos = QPoint(20, 20)
    if window._pdf_navigation_platform != "win32":
        viewport = window.scroll.viewport()
        gesture = QNativeGestureEvent(Qt.NativeGestureType.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(),
                                      2, QPointF(pos), QPointF(pos), QPointF(viewport.mapToGlobal(pos)),
                                      0.05, QPointF())
        app.sendEvent(viewport, gesture)
        window._apply_preview_zoom()
        if not 0.15 < window.zoom_level < 0.158:
            raise AssertionError("Pinch did not zoom gently from a low fit scale")

    canvas = window.canvas_left
    def wheel_zoom(angle, modifier):
        before = window.zoom_level
        wheel = QWheelEvent(QPointF(pos), QPointF(canvas.mapToGlobal(pos)), QPoint(), QPoint(0, angle),
                            Qt.MouseButton.NoButton, modifier, Qt.ScrollPhase.NoScrollPhase, False)
        app.sendEvent(canvas, wheel)
        window._apply_preview_zoom()
        return window.zoom_level - before

    if abs(wheel_zoom(120, Qt.KeyboardModifier.ControlModifier) - 0.1) > 1e-6 or window.current_page != 0:
        raise AssertionError("Modifier wheel was routed incorrectly")
    if window._pdf_navigation_platform == "win32":
        if (abs(wheel_zoom(40, Qt.KeyboardModifier.ControlModifier) - 0.1 / 3) > 1e-6
                or abs(wheel_zoom(120, Qt.KeyboardModifier.MetaModifier)) > 1e-6):
            raise AssertionError("Windows precision wheel or Ctrl shortcut was routed incorrectly")
    window._reset_pdf_navigation()
    window.fit_page()


def _click_wrap_choice(dialog, name):
    """Exercise the wired control without opening a blocking modal event loop."""
    from PyQt6.QtWidgets import QDialog, QLabel, QPushButton

    previews = dialog.findChildren(QLabel, "wrapPreview")
    button = dialog.findChild(QPushButton, name)
    if not previews or any(not label.pixmap() or label.pixmap().isNull() for label in previews):
        raise AssertionError("Missing wrapped word preview")
    if not button or not button.isEnabled():
        raise AssertionError("Missing wrapped word control")
    button.click()
    expected = QDialog.DialogCode.Accepted if name == "wrapConfirm" else QDialog.DialogCode.Rejected
    if dialog.result() != expected:
        raise AssertionError("Wrapped word control did not apply the requested choice")
    return dialog.result()


def _verify_scanned_wrap(window, root, run_scan):
    """Render with MuPDF's embedded CJK font. Only pixels reach the OCR worker."""
    import fitz
    from privacyguard.report import summarize_page_data
    from privacyguard.ui.dialogs.wrap_review_dialog import WrapReviewDialog

    source = root / "wrapped-scan.pdf"
    with fitz.open() as original, fitz.open() as scan:
        page = original.new_page(width=330, height=110)
        for index, line in enumerate(("如有相关补充材料请向受理单位及时提",
                                      "交相关文件后等待通知。",
                                      "提示，交费前请先核实。")):
            page.insert_text((20, 28 + 18 * index), line, fontname="china-s", fontsize=15)
        target = scan.new_page(width=330, height=110)
        target.insert_image(target.rect, pixmap=page.get_pixmap(matrix=fitz.Matrix(2, 2)))
        scan.save(source)
    window._handle_dropped_files([str(source)])
    window.scan_level = 2
    window.offset_x = window.offset_w = 0
    prompts = 0

    def confirm(dialog):
        nonlocal prompts
        prompts += 1
        entry = window.page_data[0]
        if len(entry.get("_pending", [])) != 2 or summarize_page_data(window.page_data)[0]:
            raise AssertionError("Wrapped scan must remain a proposal before confirmation")
        return _click_wrap_choice(dialog, "wrapConfirm")

    with patch.object(WrapReviewDialog, "exec", confirm):
        run_scan("Scanned keyword", lambda: window._start_targeted_mask_scan(["提交"], "甲"))
    entry = window.page_data[0]
    boxes = entry["manual"]
    if (prompts != 1 or len(boxes) != 2 or entry.get("_pending")
            or summarize_page_data(window.page_data)[0] != 1
            or sum(hit.get("replace_text") == "甲" for hit in boxes) != 1
            or not boxes[0]["rect"].contains(267, 22) or not boxes[1]["rect"].contains(27, 40)):
        raise AssertionError("Confirmed OCR word must cover both ends and replace only once")


def _verify_scan_directions(window, root, run_scan):
    """Exercise the frozen OCR classifier, GUI result delivery and reopened export."""
    import fitz
    import numpy as np
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from privacyguard.utils.pdf_hits import reading_turn
    from privacyguard.utils.scan_state import direction_pages

    source = root / "sideways-scan.pdf"
    output = root / "sideways-output.pdf"
    turns = (0, 90, 180, 270)
    with fitz.open() as original, fitz.open() as scan:
        page = original.new_page(width=330, height=140)
        for i, line in enumerate(("请先核对申请材料是否齐全", "办事人员应当仔细审核",
                                  "请将材料按时交到服务窗口", "第二页保留原始方向")):
            page.insert_text((18, 32+29*i), line, fontname="china-s", fontsize=17)
        for turn in turns:
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2).prerotate(turn))
            dst = scan.new_page(width=pix.width*.5, height=pix.height*.5)
            dst.insert_image(dst.rect, pixmap=pix)
        scan.save(source)
    before = source.read_bytes()
    window._handle_dropped_files([str(source)])
    previous = window.active_rules, window.custom_keyword_rules
    try:
        window.active_rules = []
        window.custom_keyword_rules = [{"enabled": True, "find": "材料", "replace": ""}]
        run_scan("Sideways scans", window.btn_scan.click)
    finally:
        window.active_rules, window.custom_keyword_rules = previous
    directions = direction_pages(window.page_data)
    if {i: d["turn"] for i, d in directions.items()} != {1: 90, 2: 180, 3: 270}:
        raise AssertionError("Missing or incorrect per-page reading directions")
    for i, turn in enumerate(turns):
        boxes = window.page_data[i]["ocr"]
        if len(boxes) != 2 or any(reading_turn(hit) != turn for hit in boxes):
            raise AssertionError("Expected exactly two oriented hits per page")
    with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "PDF Files (*.pdf)")),
          patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
        window.save_pdf()

    def pixels(page, turn):
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False)
        return np.rot90(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width), turn//90)

    with fitz.open(output) as saved, fitz.open(source) as original:
        if len(saved) != 4 or source.read_bytes() != before:
            raise AssertionError("Scan changed page count or source file")
        for i, turn in enumerate(turns):
            if saved[i].rotation or saved[i].rect != original[i].rect:
                raise AssertionError("Recognition must preserve the displayed page")
            old, new = pixels(original[i], turn), pixels(saved[i], turn)
            for x, y in ((137, 26), (69, 84)):
                roi = np.s_[2*y-10:2*y+10, 2*x-26:2*x+26]
                if old[roi].min() >= 100 or new[roi].max() >= 12:
                    raise AssertionError("Oriented output missed a target")
            if not np.array_equal(old[91:130], new[91:130]):
                raise AssertionError("Oriented output touched a neighbouring line")


def _verify_watermark_read(window, root, run_scan):
    """Exercise the actual button, original-page preview, undo and frozen OCR."""
    import fitz
    import numpy as np
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from privacyguard.utils.review_decisions import pdf_review_rows, pending_count

    source, output = root / "scan-overlay.pdf", root / "scan-overlay-out.pdf"
    with fitz.open() as original, fitz.open() as scan:
        page = original.new_page(width=330, height=140)
        for i, line in enumerate(("请先核对申请材料是否齐全", "办事人员应当仔细审核",
                                  "请将材料按时交到服务窗口", "第二页保留原始方向")):
            page.insert_text((18, 32+29*i), line, fontname="china-s", fontsize=17)
        anchor = fitz.Point(86, 118)
        page.insert_text(anchor, "SAMPLE", fontsize=46, morph=(anchor, fitz.Matrix(31)),
                         color=(.6, .6, .6), fill_opacity=.28)
        dst = scan.new_page(width=330, height=140)
        dst.insert_image(dst.rect, pixmap=page.get_pixmap(matrix=fitz.Matrix(2, 2)))
        scan.save(source)
    original_bytes = source.read_bytes()
    window._handle_dropped_files([str(source)])
    window.scan_level = 2
    previous = window.active_rules, window.custom_keyword_rules
    try:
        window.active_rules = []
        window.custom_keyword_rules = [{"enabled": True, "find": "材料", "replace": ""}]
        window.review_dock.show()
        window.refresh_review()
        for i in range(2):
            run_scan("Watermark reread", window.review_panel.watermark_button.click)
            entry = window.page_data[0]
            if (pending_count(window.page_data) != 2 or entry["ocr"] or entry["manual"]
                    or window._ocr_processed_pages):
                raise AssertionError("Expected exactly two inert positions from the page reread")
        first = next(pdf_review_rows(0, entry))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            window.review_decide(first, "excluded")
        excluded = next(r for r in pdf_review_rows(0, entry) if r["state"] == "excluded")
        window.review_panel.filter.setCurrentIndex(3)
        window.review_decide(excluded, "restore")
        if (pending_count(window.page_data) != 2 or entry["manual"] or entry["ocr"]
                or window.review_panel.filter.currentIndex() != 4):
            raise AssertionError("Restoring an excluded reread must prompt for review again")
        restored = next(r for r in pdf_review_rows(0, entry) if r["choice_key"] == first["choice_key"])
        window.review_decide(restored, "confirmed")
        if pending_count(window.page_data) != 2 or entry["manual"] or entry["ocr"]:
            raise AssertionError("A restored mask bypassed the original-page preview")
        rows = list(pdf_review_rows(0, entry))
        for row in rows:
            if not row.get("watermark"):
                raise AssertionError("Missing reread position")
            window.review_locate(row)
            window.review_decide(row, "confirmed")
        window.undo()
        if pending_count(window.page_data) != 1:
            raise AssertionError("Reread undo lost the pending position")
        window.redo()
        if pending_count(window.page_data) or len(window.page_data[0]["manual"]) != 2:
            raise AssertionError("Reread redo lost a confirmed position")
        def check_scope(_parent, title, _text, *_args):
            if title != "请核对导出范围":
                raise AssertionError("Unexpected reread export warning")
            return QMessageBox.StandardButton.Yes

        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "warning", side_effect=check_scope) as warning,
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            window.save_pdf()
            warning.assert_called_once()
        with fitz.open(output) as saved:
            pix = saved[0].get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY)
            pixels = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
            if (source.read_bytes() != original_bytes or any(
                    pixels[y*2-8:y*2+8, x*2-23:x*2+23].max() > 12 for x, y in ((137, 26), (69, 84)))):
                raise AssertionError("Confirmed reread changed the source or missed a target")
    finally:
        window.active_rules, window.custom_keyword_rules = previous


def _verify_wrapped_exports(window, root, run_scan, checks):
    """Exercise real UI commands in both source and frozen programs."""
    import secrets
    import fitz
    from docx import Document
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from privacyguard.report import summarize_page_data
    from privacyguard.ui.dialogs.wrap_review_dialog import WrapReviewDialog
    from privacyguard.utils.review_decisions import pdf_review_rows

    def save(path):
        choice = "PDF Files (*.pdf)" if path.suffix == ".pdf" else "Word (*.docx)"
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), choice)),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            window.save_pdf()
        if not path.is_file():
            raise AssertionError("Wrapped text export was not published")

    source = root / "wrapped-source.pdf"
    with fitz.open() as body, fitz.open() as original:
        page = body.new_page(width=420, height=170)
        for index, line in enumerate(("本案委托人及其代理人共同确认，原告刘德",
                                      "华，已按约定将材料提交到本院。",
                                      "其他人刘德明、刘德凯和中华路应保留。")):
            page.insert_text((27, 40 + 30 * index), line, fontname="china-s", fontsize=17)
        parent = original.new_page(width=420, height=170)
        parent.show_pdf_page(parent.rect, body, 0)
        parent.set_rotation(90)
        original.save(source)
    before = source.read_bytes()
    window._handle_dropped_files([str(source)])
    window.active_rules = []
    window.custom_keywords = ""
    window.custom_keyword_rules = [{"enabled": True, "find": "刘德华", "replace": "甲"}]
    with patch.object(WrapReviewDialog, "exec", lambda dialog: _click_wrap_choice(dialog, "wrapIndividual")):
        run_scan("Wrapped PDF", window.btn_scan.click)
    rows = list(pdf_review_rows(0, window.page_data[0]))
    if (len(rows) != 1 or rows[0]["source"] != "_pending" or len(rows[0]["parts"]) != 2
            or summarize_page_data(window.page_data)[0]):
        raise AssertionError("A wrapped name should be a single inert proposal")
    window.review_decide(rows[0], "confirmed")
    if summarize_page_data(window.page_data)[0] != 1 or len(window.page_data[0]["ocr"]) != 2:
        raise AssertionError("Wrapped PDF masks lost their association")
    window.undo()
    if not window.page_data[0].get("_pending") or window.page_data[0]["ocr"]:
        raise AssertionError("Undo did not restore the wrapped proposal")
    window.redo()
    password = secrets.token_hex(8)
    window.pdf_open_password = password
    window.pdf_edit_password = secrets.token_hex(8)
    dest = root / "wrapped-export.pdf"
    save(dest)
    with fitz.open(dest) as saved:
        if not saved.needs_pass or saved.authenticate(password) <= 0:
            raise AssertionError("Wrapped PDF export lost its open password")
        text = "".join(saved[0].get_text().split())
        if (saved[0].rotation != 90 or text.count("甲") != 1 or "原告，已按约定" not in text
                or "刘德明、刘德凯和中华路" not in text or "刘德华" in text
                or before != source.read_bytes()):
            raise AssertionError("Wrapped PDF export or source verification failed")
    checks["wrapped_pdf_review_undo_and_encrypted_export"] = True

    source = root / "wrapped-source.docx"
    doc = Document()
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "表内刘德华。"
    p = doc.add_paragraph("原告刘德")
    p.add_run().add_break()
    p.add_run("华，刘德明。")
    doc.save(source)
    before = source.read_bytes()
    window._handle_dropped_files([str(source)])
    window.active_rules = []
    window.word_replace_rules = []
    window.custom_keyword_rules = [{"enabled": True, "find": "刘德华", "replace": "甲"}]
    run_scan("Wrapped Word", window.btn_scan.click)
    dest = root / "wrapped-export.docx"
    save(dest)
    saved = Document(dest)
    if (saved.paragraphs[0].text != "原告甲\n，刘德明。" or saved.tables[0].cell(0, 0).text != "表内甲。"
            or source.read_bytes() != before):
        raise AssertionError("Wrapped Word output lost the soft break, table or adjacent text")
    checks["wrapped_word_table_and_soft_break_export"] = True


def _verify_scan_completion(window, root, word_path, sample_image, checks):
    import cv2
    import fitz
    from PyQt6.QtCore import QEventLoop, QTimer
    from PyQt6.QtWidgets import QFileDialog, QMessageBox

    def run_scan(label, start):
        errors = []
        loop = QEventLoop()
        poll, deadline = QTimer(), QTimer()
        poll.timeout.connect(lambda: loop.quit() if errors or window.active_worker is None else None)
        deadline.setSingleShot(True)
        deadline.timeout.connect(loop.quit)
        with patch.object(sys, "excepthook", side_effect=lambda _kind, error, _trace: errors.append(error)):
            start()
            if window.active_worker is None:
                raise AssertionError(f"{label}: no worker started")
            poll.start(20)
            deadline.start(20000)
            try:
                loop.exec()
            finally:
                poll.stop()
                deadline.stop()
        if errors:
            raise AssertionError(f"{label}: {type(errors[0]).__name__}: {errors[0]}") from errors[0]
        if (window.active_worker is not None or window.active_task_type is not None
                or not window.btn_scan.isEnabled() or not window.btn_cancel_scan.isHidden()):
            raise AssertionError(f"{label}: scan cleanup did not restore the controls")

    source = root / "scan.pdf"
    with fitz.open() as document:
        page = document.new_page()
        page.insert_text((25, 45), "Phone 13812345678")
        page.insert_text((25, 80), "PUBLIC TARGETED")
        page = document.new_page(width=450, height=90)
        page.insert_image(page.rect, stream=cv2.imencode(".png", sample_image)[1].tobytes())
        document.save(source)
    original = source.read_bytes()
    window.active_rules = [r"(?<!\d)1[3-9]\d{9}(?!\d)"]
    window.custom_keywords = ""
    window.custom_keyword_rules = []
    window.use_enhance = False
    window.bookmark_redact_enabled = False
    with patch.object(QMessageBox, "information", return_value=QMessageBox.StandardButton.Ok):
        window._handle_dropped_files([str(source)])
        if (window.word_preview is not None or window.word_preview_replaced is not None
                or window._word_loads or window._word_scroll_sync_timer.isActive()):
            raise AssertionError("Previous Word views still active in PDF mode")
        _verify_preview_navigation(window)
        for attempt in range(2):
            run_scan(f"PDF scan {attempt + 1}", window.btn_scan.click)
            if window._ocr_processed_pages != {0, 1} or any(not data["ocr"] for data in window.page_data.values()):
                raise AssertionError("PDF scan did not retain both text and image matches")

        output = root / "scan-export.pdf"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "PDF Files (*.pdf)")), \
                patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok):
            window.save_pdf()
        with fitz.open(output) as document:
            text = document[0].get_text()
            if "13812345678" in text or "PUBLIC" not in text or source.read_bytes() != original:
                raise AssertionError("Scan export did not remove the target or preserve the original")

        run_scan("PDF targeted scan", lambda: window._start_targeted_mask_scan(["TARGETED"], ""))
        if not window.page_data[0]["manual"]:
            raise AssertionError("Targeted scan did not retain its manual mask")

        _verify_scanned_wrap(window, root, run_scan)
        checks["scanned_keyword_wrap_confirmation"] = True
        _verify_scan_directions(window, root, run_scan)
        checks["sideways_scan_and_export"] = True
        _verify_watermark_read(window, root, run_scan)
        checks["watermark_reread_preview_and_export"] = True
        from .ink_diagnostics import verify_ink_export
        verify_ink_export(window, root, run_scan)
        checks["ink_review_and_vector_export"] = True

        window._handle_dropped_files([str(word_path)])
        _verify_word_image(window)
        checks["word_preview_lazy_reopen"] = True
        run_scan("Word scan", window.btn_scan.click)
        if not any(data["ocr"] for data in window.word_data.values()):
            raise AssertionError("Word scan did not retain replacement matches")
        _verify_wrapped_exports(window, root, run_scan, checks)


def _verify_watermark_open(window, root):
    """Exercise the lazy prompt, progress and editing modules in the frozen app."""
    import fitz
    from PyQt6.QtCore import QEventLoop, QTimer
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from privacyguard.session_store import SessionStore
    from privacyguard.utils.watermark import page_lines

    def has_tiles(doc):
        return [len(page_lines(doc[n])) for n in (1, 2, 3)] == [17, 17, 7]

    source, output = root / "watermark.pdf", root / "watermark-checked.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((47, 95), "KEEP")
        page.insert_text((55, 315), "COLUMN", rotate=90)
        origin = fitz.Point(128, 421)
        page.insert_text(origin, "DRAFT", fontsize=54, color=(.7, .7, .7),
                         morph=(origin, fitz.Matrix(45)))
        for label in ("示例" + "0" * 17, "示例（" + "0" * 17 + "）"):
            page = doc.new_page()
            page.insert_text((42, 55), "KEEP GRID BODY")
            for y in (-100, 200, 500, 800):
                for x in (-280, 20, 320, 620):
                    point = fitz.Point(x, y)
                    page.insert_text(point, label, fontsize=18, fontname="china-s",
                                     fill_opacity=.2, morph=(point, fitz.Matrix(45)))
        page = doc.new_page()
        scan = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 84), False)
        scan.clear_with(245)
        page.insert_image(page.rect, pixmap=scan)
        page.insert_text((42, 55), "KEEP GRID BODY")
        for y in (195, 415, 635):
            for x in (62, 332):
                point = fitz.Point(x, y)
                page.insert_text(point, "遥川资料室", fontsize=24, fontname="china-s",
                                 fill_opacity=.18, morph=(point, fitz.Matrix(36)))
        doc.save(source, deflate=True)
    before = source.read_bytes()

    def continue_after_review(parent, title, *args, **kwargs):
        if parent is not window or title != "请核对导出范围":
            raise AssertionError("Unexpected watermark export warning")
        return QMessageBox.StandardButton.Yes

    with (patch.object(window, "_session_store", SessionStore(root / "watermark-session")),
          patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as ask,
          patch.object(QMessageBox, "information", return_value=QMessageBox.StandardButton.Ok)):
        window._handle_dropped_files([str(source)])
        loop = QEventLoop()
        poll, limit = QTimer(loop), QTimer(loop)

        def ready():
            prompt = getattr(window, "_watermark_probe", None)
            if prompt is None or prompt.banner is not None:
                loop.quit()

        poll.timeout.connect(ready)
        limit.timeout.connect(loop.quit)
        poll.start(20)
        limit.start(3000)
        loop.exec()
        poll.stop()
        limit.stop()
        probe = getattr(window, "_watermark_probe", None)
        if (not probe or not probe.banner or not probe.banner.isVisible()
                or window._pdf_modified or "DRAFT" not in window.doc[0].get_text()
                or not has_tiles(window.doc)):
            raise AssertionError("Missing read-only watermark prompt")
        probe.banner.accept.click()
        if (ask.called or not window._pdf_modified or "DRAFT" in window.doc[0].get_text()
                or any(len(page_lines(window.doc[n])) != 1 for n in (1, 2, 3))):
            raise AssertionError("Watermark confirmation failed")
        window.undo()
        if "DRAFT" not in window.doc[0].get_text() or not has_tiles(window.doc):
            raise AssertionError("Watermark undo failed")
        window.redo()
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "")),
              patch.object(QMessageBox, "warning", side_effect=continue_after_review),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            window.save_pdf()
        with fitz.open(output) as result:
            body = result[0].get_text()
            if ("DRAFT" in body or "KEEP" not in body or "COLUMN" not in body
                    or any(len(page_lines(result[n])) != 1 or "KEEP GRID BODY" not in result[n].get_text()
                           for n in (1, 2, 3))
                    or not result[3].get_image_info()
                    or result.is_repaired or source.read_bytes() != before):
                raise AssertionError("Watermark export changed other content")


def _verify_word_image(window, *, page_timeout_ms=20000, image_timeout_ms=6000):
    """Give the first WebEngine process its own startup budget, then verify the actual image."""
    from time import monotonic

    from PyQt6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    poll, deadline = QTimer(), QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    started = monotonic()
    page_ready = None
    decoded = None
    active = True
    pending = False
    state = "page not ready"

    def received(result):
        nonlocal pending, decoded, state
        if not active:
            return
        pending = False
        if result == [True, 40, 30]:
            decoded = monotonic()
            loop.quit()
        else:
            state = "missing image" if result == [] else "image incomplete or wrong size"

    def inspect():
        nonlocal pending, page_ready, state
        if pending or not window._word_preview_ready:
            return
        if page_ready is None:
            page_ready = monotonic()
            deadline.start(image_timeout_ms)
        pending = True
        state = "waiting for image response"
        window.word_preview.page().runJavaScript(
            """(() => {
                const image = document.querySelector('img');
                if (!image) return [];
                image.loading = 'eager';
                return [image.complete, image.naturalWidth, image.naturalHeight];
            })()""", received)

    poll.timeout.connect(inspect)
    poll.start(50)
    deadline.start(page_timeout_ms)
    try:
        loop.exec()
    finally:
        active = False
        poll.stop()
        deadline.stop()
    if decoded is None:
        raise AssertionError(f"Word preview self-test failed: {state}")
    return {"page_ms": round((page_ready - started) * 1000),
            "image_ms": round((decoded - page_ready) * 1000)}


def run_self_test(window_factory=None, report_path=None):
    import cv2
    import fitz
    import mammoth
    import numpy as np
    import pyexpat
    from decimal import Decimal
    from docx import Document
    from PIL import Image
    from PyQt6.QtWidgets import QApplication
    from privacyguard import __version__
    from privacyguard.ocr.rapidocr import RapidOCREngine
    from privacyguard.utils.app_paths import resource_root
    from privacyguard.utils.helpers_pdf import build_result_doc_from_segments
    from privacyguard.utils.helpers_word_rules import build_word_rule_matches
    from privacyguard.utils.helpers_word_doc import replace_matches_in_paragraph

    checks = {}
    report = {"status": "failed", "version": __version__, "checks": checks}
    try:
        # No network is permitted, including an implicit first-use model download.
        with patch.object(socket.socket, "connect", side_effect=RuntimeError("Network forbidden in self-test")):
            parser = pyexpat.ParserCreate()
            parser.Parse("<document>ok</document>", True)
            checks["xml"] = True
            checks["decimal"] = Decimal("0.1") + Decimal("0.2") == Decimal("0.3")
            with tempfile.TemporaryDirectory(prefix="pg_selftest_") as tmp:
                root = Path(tmp)
                image = root / "embedded.png"
                Image.new("RGB", (40, 30), "blue").save(image)
                doc = Document()
                doc.add_paragraph("PHONE 13812345678")
                doc.add_picture(str(image))
                path = root / "embedded.docx"
                doc.save(path)
                with path.open("rb") as handle:
                    converted = mammoth.convert_to_html(handle).value
                if "<img" not in converted or "13812345678" not in converted:
                    raise AssertionError("Embedded-image Word conversion failed")
                matches = build_word_rule_matches(doc.paragraphs[0].text,
                          [{"enabled": True, "mode": "exact", "find": "13812345678", "replace": "*"}], "*")
                replace_matches_in_paragraph(doc.paragraphs[0], matches)
                doc.save(root / "redacted.docx")
                if "13812345678" in Document(root / "redacted.docx").paragraphs[0].text:
                    raise AssertionError("Word export replacement failed")
                checks["docx_image_preview_and_replace"] = True
                with fitz.open() as pdf:
                    p = pdf.new_page(width=300, height=400)
                    p.insert_text((10, 40), "PUBLIC")
                    p.insert_text((10, 250), "SECRET_OUTSIDE")
                    with build_result_doc_from_segments(pdf, [[{"src_pno": 0, "y_min": 0, "y_max": 100}]]) as result:
                        raw = result.tobytes(garbage=2, clean=True)
                        with fitz.open(stream=raw, filetype="pdf") as saved:
                            secret = b"SECRET_OUTSIDE".hex().encode()
                            for xref in range(1, saved.xref_length()):
                                if saved.xref_is_stream(xref) and secret in saved.xref_stream(xref).lower():
                                    raise AssertionError("Extracted PDF retained hidden source")
                checks["pdf_vector_region_security"] = True
                from privacyguard.utils.guarded_regex import find_spans, _service
                if find_spans(r"1[3-9]\d{9}", "PHONE 13812345678") != [[6,17]]:
                    raise AssertionError("Isolated regex process failed")
                _service.close()
                checks["isolated_regex_worker"] = True
                from privacyguard.utils.word_parts import apply_word_rules
                from privacyguard.utils.export_transaction import save_verified_docx, save_verified_pdf
                rich = Document()
                rich.add_paragraph("SECRET KEEP")
                rich.core_properties.author = "SECRET"
                apply_word_rules(rich, [{"enabled":True,"mode":"exact","find":"SECRET","replace":"REMOVED"}], "REMOVED")
                save_verified_docx(rich, root/"verified.docx")
                if "SECRET" in Document(root/"verified.docx").core_properties.author:
                    raise AssertionError("Word property redaction failed")
                from privacyguard.utils.pdf_sanitize import prepare_pdf_output
                with fitz.open() as hidden_pdf:
                    hidden_pdf.new_page().insert_text((20,40), "KEEP")
                    hidden_pdf.embfile_add("hidden.txt", b"SECRET_ATTACHMENT")
                    rebuilt = prepare_pdf_output(hidden_pdf, "raster")
                    try:
                        save_verified_pdf(rebuilt, root/"raster.pdf", {"garbage":4}, {}, policy="raster")
                    finally:
                        rebuilt.close()
                checks["verified_word_and_pixel_pdf_exports"] = True
                from .ink_diagnostics import verify_source_covers
                verify_source_covers(root)
                checks["verified_source_covers"] = True
                from privacyguard.utils.pdf_inventory import inventory_pdf
                from privacyguard.utils.export_transaction import ExportValidationError
                with fitz.open(stream=synthetic_sparse_pdf(), filetype="pdf") as sparse:
                    if inventory_pdf(sparse)["xml"] != 1:
                        raise AssertionError("Sparse PDF inventory lost attached metadata")
                    page = sparse[0]
                    region = page.search_for("TEST_SECRET")[0]
                    page.add_redact_annot(region, fill=(0, 0, 0))
                    page.apply_redactions()
                    from PyQt6.QtCore import QRectF
                    masks = {0: {"manual": [QRectF(region.x0, region.y0, region.width, region.height)]}}
                    prepare_pdf_output(sparse, "sanitize")
                    target = root / "sparse-verified.pdf"
                    save_verified_pdf(sparse, target, {"garbage": 2, "clean": True}, masks, policy="sanitize")
                    with fitz.open(target) as saved:
                        text = saved[0].get_text()
                        if "TEST_SECRET" in text or "KEEP_VISIBLE" not in text or saved.get_xml_metadata():
                            raise AssertionError("Sparse PDF export verification failed")
                with fitz.open(stream=synthetic_sparse_pdf(reference_missing=True), filetype="pdf") as incomplete:
                    try:
                        inventory_pdf(incomplete)
                    except ExportValidationError:
                        pass
                    else:
                        raise AssertionError("Missing referenced PDF object was ignored")
                checks["sparse_pdf_export_and_broken_reference_guard"] = True
                from privacyguard.utils.document_source import SourceRevision
                source = root / "reviewed.pdf"
                source.write_bytes(synthetic_sparse_pdf())
                revision = SourceRevision.capture(source)
                output = root / "existing.pdf"
                output.write_bytes(b"previous export")
                with fitz.open(stream=source.read_bytes(), filetype="pdf") as reviewed:
                    with fitz.open() as replacement:
                        replacement.new_page()
                        replacement.save(source)
                    try:
                        save_verified_pdf(reviewed, output, {"garbage": 2, "clean": True}, {}, source,
                                          source_revision=revision)
                    except ExportValidationError as exc:
                        if "原件在打开后已更新" not in str(exc):
                            raise
                    else:
                        raise AssertionError("Changed source was accepted")
                if output.read_bytes() != b"previous export" or any(root.glob(".pg-export-*")):
                    raise AssertionError("Blocked export changed the destination or left a temporary file")
                checks["reviewed_source_and_destination_guard"] = True
                from privacyguard.ocr.financial_candidates import collect_financial_candidates
                with fitz.open() as fields_pdf:
                    page = fields_pdf.new_page()
                    number = "１２３４ ５６７８-９０１２"
                    page.insert_text((30, 60), "银行账号：" + number, fontname="china-s")
                    page.insert_text((30, 90), "订单编号：" + number, fontname="china-s")
                    page.set_rotation(90)
                    hits, limited = collect_financial_candidates(page)
                    if limited or len(hits) != 1 or number in repr(hits):
                        raise AssertionError("Labeled finance field was not isolated")
                    x, y, width, height = hits[0]["geometry"]
                    area = fitz.Rect(x, y, x + width, y + height) * page.derotation_matrix
                    if page.get_textbox(area).strip() != number:
                        raise AssertionError("Finance candidate missed its original character geometry")
                checks["position_scoped_financial_candidates"] = True
                from privacyguard.ocr.pdf_keyword_hits import collect_pdf_keyword_hits
                from privacyguard.utils.literal_keywords import compile_keyword_patterns
                with fitz.open() as phrases:
                    page = phrases.new_page()
                    page.insert_text((30, 60), "2025 年预算与2026 年预算", fontname="china-s")
                    matches = list(collect_pdf_keyword_hits(page, compile_keyword_patterns(["2025年"])))
                    if len(matches) != 1 or page.get_textbox(matches[0][0]).strip() != "2025 年":
                        raise AssertionError("Full PDF keyword was split or wrong occurrence located")
                    area = matches[0][0]
                    masks = {0: {"manual": [QRectF(area.x0, area.y0, area.width, area.height)]}}
                    warned = root / "warned.pdf"
                    warned.write_bytes(b"previous output")
                    if save_verified_pdf(phrases, warned, {}, masks,
                                         confirm_text_warnings=lambda pages: pages != (1,)) is not None:
                        raise AssertionError("Returning to review published an export")
                    if warned.read_bytes() != b"previous output":
                        raise AssertionError("Warning choice changed the previous output")
                    if save_verified_pdf(phrases, warned, {}, masks,
                                         confirm_text_warnings=lambda pages: pages == (1,)) != 1:
                        raise AssertionError("Explicit warning confirmation did not publish")
                    with fitz.open(warned) as saved:
                        if "2026 年预算" not in saved[0].get_text():
                            raise AssertionError("Confirmed warning output failed reopen check")
                checks["literal_phrase_and_export_warning_choice"] = True
                img = np.full((180, 900, 3), 255, dtype=np.uint8)
                cv2.putText(img, "PHONE 13812345678", (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.7, (0, 0, 0), 3)
                recognized = "".join(r.text for r in RapidOCREngine().recognize(img))
                if "13812345678" not in re.sub(r"\s+", "", recognized):
                    raise AssertionError("Real offline OCR inference did not recognize synthetic phone")
                checks["offline_ocr_real_inference"] = True
                checks["version_resource"] = (resource_root() / "version.txt").read_text().strip() == __version__
                if window_factory:
                    from PyQt6.QtWidgets import QMessageBox
                    def unexpected_dialog(*_args, **_kwargs):
                        raise AssertionError("Unexpected error dialog in GUI smoke check")
                    app = QApplication.instance() or QApplication(["PrivacyGuard-self-test"])
                    with (patch.object(QMessageBox, "critical", side_effect=unexpected_dialog),
                          patch.object(QMessageBox, "warning", side_effect=unexpected_dialog)):
                        window = window_factory()
                        try:
                            window.show()
                            if window.word_preview is not None or window._word_preview_resources is not None:
                                raise AssertionError("Unexpected preview initialization before opening Word")
                            window._open_word_docx(str(path))
                            if not window.word_doc or "word_image_" not in window._word_base_html:
                                raise AssertionError("Application Word image preview was not built")
                            report["word_preview"] = _verify_word_image(window)
                            _verify_scan_completion(window, root, path, img, checks)
                            checks["pdf_preview_navigation"] = True
                            checks["scan_completion_and_export"] = True
                            _verify_watermark_open(window, root)
                            checks["watermark_prompt_undo_and_export"] = True
                        finally:
                            window.close()
                            app.processEvents()
                    checks["mainwindow_and_docx_open_close"] = True
        if not all(checks.values()):
            raise AssertionError("One or more smoke checks failed")
        report["status"] = "ok"
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"
        try:
            from privacyguard.ocr.rapidocr import RapidOCREngine
            if RapidOCREngine._shared_last_error:
                detail += "\n[engine] " + RapidOCREngine._shared_last_error[-3000:]
        except Exception:
            pass
        report["error"] = detail
    payload = json.dumps(report, ensure_ascii=False)
    if report_path is not None:
        Path(report_path).write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return int(report["status"] != "ok")
