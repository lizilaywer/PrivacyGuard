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


def _thin_ink_rim(path):
    """A thin coloured oval on a printed page is an outline, not a solid patch."""
    items = path["items"]
    rgb = path.get("color") or ()
    box = fitz.Rect(path["rect"])
    if (path["type"] != "s" or len(items) != 4 or len(rgb) != 3 or max(rgb) - min(rgb) < .35
            or path["width"] > min(6, box.width / 20, box.height / 20)):
        return False
    # Require four connected quarter arcs, each tangential to the ellipse.
    # A scribble, straight stroke, filled disk or rectangular cover stays protected.
    for i, item in enumerate(items):
        if item[0] != "c" or item[1] != items[i - 1][-1]:
            return False
        for axis, length in enumerate((box.width, box.height)):
            a, b, c, d = (point[axis] for point in item[1:])
            if abs(abs(d - a) * 2 - length) > .1:
                return False
            offsets = sorted((abs(b - a), abs(c - d)))
            # A cubic quarter-circle handle is about 0.55228 radii long.
            if offsets[0] > .1 or abs(offsets[1] / length - .27614) > .01:
                return False
    return len({tuple(item[1]) for item in items}) == 4


def _opaque_path(path):
    # Grids, thin underlines and translucent highlighters are not blackouts.
    if "f" in path["type"] and path.get("fill_opacity", 1) >= 0.95:
        rect = fitz.Rect(path["rect"])
        if min(rect.width, rect.height) >= 2:
            return rect
    if "s" in path["type"] and path.get("stroke_opacity", 1) >= 0.95 and path.get("width", 0) >= 4:
        if _thin_ink_rim(path):
            return None
        r = path["width"] / 2
        return fitz.Rect(path["rect"]) + (-r, -r, r, r)
    return None


def _native_covers(page):
    # A white page background drawn BEFORE text must stay selectable. Check
    # paint order as well as geometry, without extracting images or fonts.
    log = paint_log(page, annotations=True)
    hidden = [bounds for kind, bounds in log if kind == "ignore-text"]
    paths = any(kind in ("fill-path", "stroke-path") for kind, _ in log)
    if not paths and not hidden and not any(kind == "fill-image" for kind, _ in log[1:]):
        return
    # A pasted opaque patch can itself be an image. Keep a separate list of
    # visible text so that the ordinary hidden OCR layer of a scan is not
    # mistaken for printed content that was later obscured by its scan.
    by_seq = {p["seqno"]: p for p in display_drawings(page)} if paths else {}
    earlier, printed = [], []
    sample = None
    paper = page.rect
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
        # OCR can be added AFTER a patch. Do not sample full scans or scan
        # strips, where the image normally supplies the visible text itself.
        patch = bool(hidden) and 4 <= box.width < paper.width * .95 and 4 <= box.height < paper.height * .95
        budget -= len(targets) + (len(hidden) if patch else 0)
        if budget < 0:
            # Contain pathological drawing lists without an unbounded search.
            yield page.rect * page.derotation_matrix
            return
        # Adjacent scan strips can overlap slightly at a seam.
        margin = 1 if kind == "fill-image" else 0
        if any(x0 < box.x1 - margin and x1 > box.x0 + margin
               and y0 < box.y1 - margin and y1 > box.y0 + margin for x0, y0, x1, y1 in targets):
            yield box * page.derotation_matrix
        elif patch and any(box.intersects(b) for b in hidden):
            # A solid patch over invisible OCR must not leave selectable
            # text. Reuse one bounded grayscale view, ignoring edge blending.
            if sample is None:
                scale = min(2, 800 / max(paper.width, paper.height))
                matrix = fitz.Matrix(scale, scale)
                sample = page.get_pixmap(matrix=matrix, colorspace=fitz.csGRAY, annots=False)
            inside = ((box & paper) * matrix + (2, 2, -2, -2)).irect
            budget -= inside.get_area()
            if budget < 0:
                yield paper * page.derotation_matrix
                return
            if inside.width >= 2 and inside.height >= 2 and sample.color_count(clip=inside) == 1:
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


def render_visible(page, dpi, *, clip=None):
    """The screen appearance, excluding form values and /Redact previews."""
    scale = dpi / 72
    matrix = fitz.Matrix(scale, scale)
    device = ((page.rect if clip is None else clip) * matrix).irect
    if not 72 <= dpi <= 240 or device.width * device.height > 24_000_000:
        raise ExportValidationError("页面超出纯图导出像素上限，请先拆分或裁剪页面。")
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
