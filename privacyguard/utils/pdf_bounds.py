# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Remove excluded paper edges on working copies, including pre-existing crops."""

import fitz

from .export_transaction import ExportValidationError


def paper_box(page):
    """PyMuPDF CropBox uses absolute x coordinates and a top-relative y."""
    media = page.mediabox
    return fitz.Rect(media.x0, 0, media.x1, media.height)


def cropped_page(page):
    return any(abs(a - b) > 0.001 for a, b in zip(paper_box(page), page.cropbox))


def retain_region(page, visible):
    """Remove content outside a given unrotated, crop-local rectangle.

    Mutates only an isolated export/extraction page. Must be called at rotation
    zero. Convert to full paper first, then physically excise all four margins.
    Merely resetting CropBox, or supplying a clip to show_pdf_page, is unsafe.
    """
    if page.rotation:
        raise ValueError("保留区域需要使用原页方向。")
    crop = page.cropbox
    media = page.mediabox
    keep = fitz.Rect(visible) & page.rect
    if keep.is_empty or keep.is_infinite:
        raise ExportValidationError("保留的页面区域无效。")
    width, height = keep.width, keep.height
    full = paper_box(page)
    if abs(page.rect.width - crop.width) > 0.01 or abs(page.rect.height - crop.height) > 0.01:
        raise ExportValidationError("页面使用特殊缩放，无法安全清除裁边。请使用纯图导出。")
    dx, dy = crop.x0 - full.x0, crop.y0
    keep += (dx, dy, dx, dy)
    page.set_cropbox(full)
    bounds = page.rect
    keep &= bounds
    if abs(keep.width - width) > 0.01 or abs(keep.height - height) > 0.01:
        raise ExportValidationError("页面裁边超出纸面。请使用纯图导出。")
    edges = (
        fitz.Rect(0, 0, bounds.x1, keep.y0),
        fitz.Rect(0, keep.y1, bounds.x1, bounds.y1),
        fitz.Rect(0, keep.y0, keep.x0, keep.y1),
        fitz.Rect(keep.x1, keep.y0, bounds.x1, keep.y1),
    )
    changed = False
    for rect in edges:
        if not rect.is_empty:
            page.add_redact_annot(rect, fill=False, cross_out=False)
            changed = True
    if changed:
        if not page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_PIXELS, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED
        ):
            raise ExportValidationError("无法清除裁边外的内容，请改用纯图导出。")
        # Preserve content coordinates while consolidating all paper boxes.
        page.set_mediabox(fitz.Rect(media.x0 + keep.x0, media.y1 - keep.y1, media.x0 + keep.x1, media.y1 - keep.y0))
    if cropped_page(page) or abs(page.rect.width - width) > 0.01 or abs(page.rect.height - height) > 0.01:
        raise ExportValidationError("清除裁边后页尺寸异常，请改用纯图导出。")
    verify_visible_text(page)


def verify_visible_text(page):
    """A live form may still reference content originally outside a clip."""
    bounds = page.rect * page.derotation_matrix
    for span in page.get_texttrace():
        for char in span.get("chars", ()):
            # An origin is stable even when a subset font reports an oversized
            # character rectangle. Ignore partly visible glyphs at the margin.
            x, y = char[2]
            if not (
                bounds.x0 - 0.1 <= x <= bounds.x1 + 0.1 and bounds.y0 - 0.1 <= y <= bounds.y1 + 0.1
            ) and not fitz.Rect(char[3]).intersects(bounds):
                raise ExportValidationError("保留区域外仍含文字，无法确认已清理。请改用纯图导出。")


def clear_crop_margins(page):
    if not cropped_page(page):
        return
    angle = page.rotation
    try:
        page.set_rotation(0)
        retain_region(page, page.rect)
    finally:
        page.set_rotation(angle)
