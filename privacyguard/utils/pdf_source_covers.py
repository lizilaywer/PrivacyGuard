# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Retain visible source covers, never their underlying selectable content.

Only disposable output pages are flattened. A source appearance is painted as
seen, never guessed from its bounding box. An unapplied /Redact is different:
its geometry must be made opaque even when it has no visible appearance.
"""
import fitz

from .export_transaction import ExportValidationError
from .pdf_paint import display_drawings, native_page, paint_log


def visible_annotations(page):
    """Exclude widgets, links, invisible notes and unapplied redact previews."""
    for annot in page.annots():
        if annot.type[0] == fitz.PDF_ANNOT_REDACT:
            continue
        if annot.flags & (fitz.PDF_ANNOT_IS_HIDDEN | fitz.PDF_ANNOT_IS_NO_VIEW):
            continue
        if annot.opacity != 0 and (annot.rect * page.rotation_matrix).intersects(page.rect):
            yield annot


def _opaque_path(path):
    # Grids, thin underlines and translucent highlighters are not blackouts.
    if "f" in path["type"] and path.get("fill_opacity", 1) >= 0.95:
        rect = fitz.Rect(path["rect"])
        if min(rect.width, rect.height) >= 2:
            return rect
    if "s" in path["type"] and path.get("stroke_opacity", 1) >= 0.95 and path.get("width", 0) >= 4:
        r = path["width"] / 2
        return fitz.Rect(path["rect"]) + (-r, -r, r, r)
    return None


def _native_covers(page):
    # A white page background drawn BEFORE text must stay selectable. Check
    # paint order as well as geometry. Do not request image or font payloads.
    log = paint_log(page, annotations=True)
    paths = any(kind in ("fill-path", "stroke-path") for kind, _ in log)
    if not paths and not any(kind == "fill-image" for kind, _ in log[1:]):
        return
    # A pasted opaque patch can itself be an image. Keep a separate list of
    # visible text so that the ordinary hidden OCR layer of a scan is not
    # mistaken for printed content that was later obscured by its scan.
    by_seq = {p["seqno"]: p for p in display_drawings(page)} if paths else {}
    earlier, printed = [], []
    budget = 2_000_000
    for seq, (kind, bounds) in enumerate(log):
        if kind in ("fill-text", "stroke-text", "ignore-text"):
            earlier.append(bounds)
            if kind != "ignore-text":
                printed.append(bounds)
            continue
        if kind == "fill-image":
            box = fitz.Rect(bounds)
            earlier.append(bounds)
            targets = printed
        elif seq in by_seq:
            box = _opaque_path(by_seq[seq])
            targets = earlier
        else:
            continue
        if box is None:
            continue
        budget -= len(targets)
        if budget < 0:
            # Contain pathological drawing lists without an unbounded search.
            yield page.rect * page.derotation_matrix
            return
        # Adjacent scan strips can overlap slightly at a seam.
        margin = 1 if kind == "fill-image" else 0
        if any(x0 < box.x1 - margin and x1 > box.x0 + margin
               and y0 < box.y1 - margin and y1 > box.y0 + margin for x0, y0, x1, y1 in targets):
            yield box * page.derotation_matrix
        if kind == "fill-image":
            printed.append(bounds)


def cover_regions(page):
    """Boxes only drive page fallback and link removal, never opaque painting."""
    regions = [fitz.Rect(a.rect) for a in visible_annotations(page)]
    if not regions or any(kind == fitz.PDF_ANNOT_LINK for _, kind, _ in page.annot_xrefs()):
        regions.extend(_native_covers(page))
    return regions


def remove_covered_links(page, areas):
    """Read links before changing /Rotate. MuPDF caches display coordinates."""
    if not any(kind == fitz.PDF_ANNOT_LINK for _, kind, _ in page.annot_xrefs()):
        return
    from .pdf_vector_guard import incoming_areas

    protected = areas + list(incoming_areas(page))
    if protected:
        transform = page.derotation_matrix
        for link in page.get_links():
            box = link["from"] * transform
            if any(box.intersects(rect) for rect in protected):
                page.delete_link(link)


def render_visible(page, dpi, *, clip=None, unrotated=False):
    """The screen appearance, excluding form values and /Redact previews."""
    scale = dpi / 72
    rect = (page.rect * page.derotation_matrix if unrotated else page.rect) if clip is None else clip
    device = (rect * fitz.Matrix(scale, scale)).irect
    if not 72 <= dpi <= 240 or device.width * device.height > 24_000_000:
        raise ExportValidationError("页面超出纯图导出像素上限，请先拆分或裁剪页面。")
    matrix = fitz.Matrix(scale, scale)
    if unrotated:
        matrix = page.derotation_matrix * matrix
    args = dict(matrix=matrix, colorspace=fitz.csRGB, alpha=False, clip=clip)
    if not page.annot_xrefs():
        return page.get_pixmap(annots=False, **args), scale
    # Render only the selected appearances. get_pixmap(annots=True) would
    # publish form values, and annots=False would expose covered text.
    mu = fitz.mupdf
    display = fitz.DisplayList(mu.FzRect(*page.rect))
    dev = mu.fz_new_list_device(display.this)
    try:
        mu.fz_run_page_contents(native_page(page), dev, mu.FzMatrix(), mu.FzCookie())
        for annot in visible_annotations(page):
            mu.pdf_run_annot(annot.this, dev, mu.FzMatrix(), mu.FzCookie())
    finally:
        mu.fz_close_device(dev)
    return display.get_pixmap(**args), scale


def copy_protected_clip(target, rect, page, visible):
    """Render only the kept region. No source XObject is grafted to the output."""
    from .pdf_vector_guard import incoming_areas
    from .pdf_exposure import has_inline_alternatives

    pending = list(incoming_areas(page))
    if not pending and not cover_regions(page) and not has_inline_alternatives(page):
        return False
    pix, scale = render_visible(page, 180, clip=visible)
    matrix = page.rotation_matrix * fitz.Matrix(scale, scale)
    for area in pending:
        bounds = (area * matrix).irect & pix.irect
        if not bounds.is_empty and not pix.set_rect(bounds, (0, 0, 0)):
            raise ExportValidationError("原有涂黑批注写入失败，请复核页面。")
    target.insert_image(rect, pixmap=pix, keep_proportion=False)
    return True
