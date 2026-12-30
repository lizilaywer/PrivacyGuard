# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic desktop check for mark review and irreversible PDF export."""

def make_sample():
    import math

    import fitz
    with fitz.open() as doc:
        p = doc.new_page(width=420, height=255)
        p.insert_text((22, 30), "SAMPLE   2026")
        p.insert_text((175, 127), "经办人签字：", fontname="china-s", fontsize=13)
        pale = (1., .92, .92)
        ring = p.new_shape()
        ring.draw_circle((94, 123), 42)
        for i in range(20):
            t = math.pi*i/10
            ring.draw_line((94+23*math.cos(t), 123+23*math.sin(t)),
                           (94+31*math.cos(t), 123+31*math.sin(t)))
        ring.finish(color=pale, width=2.3, closePath=False)
        ring.commit()
        p.draw_polyline([(263, 126), (296, 100), (283, 140), (311, 117),
                         (322, 131), (353, 110)], closePath=False, width=2)
        return doc.tobytes()


def verify_source_covers(root):
    """Exercise the packaged renderer and actual saved bytes in all modes."""
    import fitz
    from .utils.export_transaction import save_verified_pdf
    from .utils.pdf_redaction import PdfRedaction
    from .utils.pdf_sanitize import POLICIES, prepare_pdf_output

    with fitz.open() as src:
        page = src.new_page(width=280, height=180)
        page.insert_text((25, 42), "ANNOTATION")
        page.insert_text((25, 91), "RECTANGLE")
        annot = page.add_rect_annot((16, 21, 128, 55))
        annot.set_colors(stroke=(0, 0, 0), fill=(0, 0, 0))
        annot.update()
        page.draw_rect((16, 70, 128, 104), fill=(0, 0, 0), color=None)
        page.set_rotation(90)
        for mode in POLICIES:
            job = PdfRedaction(src, {}, (0, 0, 0), mode)
            path = root / ("cover-" + mode + ".pdf")
            with fitz.open(stream=src.tobytes(), filetype="pdf") as work:
                if mode != "raster":
                    job.apply_vector(work)
                out = prepare_pdf_output(work, mode, redaction=job)
                try:
                    save_verified_pdf(out, path, {}, {}, policy=mode, redaction=job,
                                      confirm_text_warnings=lambda pages: True)
                finally:
                    if work is not out:
                        out.close()
            with fitz.open(path) as saved:
                p = saved[0]
                if p.get_text() or p.get_fonts() or list(p.annots()):
                    raise AssertionError("A covered source layer survived export")
                for y in (28, 77):
                    clip = fitz.Rect(25, y, 119, y+20) * page.rotation_matrix
                    if max(p.get_pixmap(clip=clip, annots=False).samples):
                        raise AssertionError("A visible cover disappeared")


def verify_ink_export(window, root, run_scan):
    import fitz
    from unittest.mock import patch
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from .utils.review_decisions import pdf_review_rows, pending_count

    source = root / "sample-ink.pdf"
    output = root / "sample-redacted.pdf"
    original = make_sample()
    source.write_bytes(original)
    window._handle_dropped_files([str(source)])
    previous = window.active_rules, window.custom_keyword_rules, window.scan_level
    try:
        window.active_rules = ["__SIGNATURE_DETECTION__", "__SEAL_DETECTION__"]
        window.custom_keyword_rules = []
        window.scan_level = 1.5
        run_scan("Check seal and signing field", window.btn_scan.click)
        entry = window.page_data[0]
        rows = list(pdf_review_rows(0, entry))
        if (len(rows) != 2 or entry["ocr"] or entry["manual"]
                or not all(r.get("ink") and r["source"] == "_pending" for r in rows)):
            raise AssertionError("Expected two unconfirmed graphic positions")
        window.review_panel.clear_preview()
        window.review_decide(rows[0], "confirmed")
        if pending_count(window.page_data) != 2:
            raise AssertionError("Accepted a graphic without a preview")
        for row in rows:
            window.review_locate(row)
            window.review_decide(row, "confirmed")
        window.undo()
        if pending_count(window.page_data) != 1:
            raise AssertionError("Ink undo failed")
        window.redo()
        if pending_count(window.page_data) or len(window.page_data[0]["manual"]) != 2:
            raise AssertionError("Ink redo failed")
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            window.save_pdf()
        with fitz.open(output) as saved:
            page = saved[0]
            if (source.read_bytes() != original or "SAMPLE" not in page.get_text()
                    or "经办人签字：" not in page.get_text()
                    or any(item["type"] != "f" for item in page.get_drawings())):
                raise AssertionError("Export retained a path or changed unrelated content")
            pixels = page.get_pixmap(colorspace=fitz.csGRAY)
            if pixels.pixel(94, 123)[0] or pixels.pixel(308, 116)[0]:
                raise AssertionError("Missing printed seal or signature mask")
    finally:
        window.active_rules, window.custom_keyword_rules, window.scan_level = previous
