# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Distinguish covered drawings from strokes that cross a protected edge.

MuPDF can expand a stroke's bounds by ten line widths when deciding if it
is covered. Switching to remove-on-touch for all masks would erase adjacent
lines and table borders. Only allow that operation on an isolated set of
entirely covered shapes. Where the distinction is unsafe, rebuild that page
from the untouched visible pixels before any destructive edit.
"""

import math

import fitz

from .export_transaction import ExportValidationError


def _overlap(box, masks):
    x0, y0, x1, y1 = box
    return any(m.x0 < x1 and m.x1 > x0 and m.y0 < y1 and m.y1 > y0 for m in masks)


def _preview_fits_parts(page, annot, parts):
    """Never narrow a pending /Redact whose appearance covers extra content."""
    mu = fitz.mupdf
    # annot.vertices also reads /Vertices or /L before /QuadPoints. Neither
    # alternative, nor a truncated array, is authority to reveal a gap.
    obj = mu.pdf_annot_obj(annot.this)
    points = mu.pdf_dict_gets(obj, "QuadPoints")
    if (mu.pdf_array_len(points) != 8 * len(parts)
            or any(not mu.pdf_is_null(mu.pdf_dict_gets(obj, k)) for k in ("Vertices", "L"))
            or any(not mu.pdf_is_number(mu.pdf_array_get(points, i)) for i in range(8 * len(parts)))):
        return False

    class Preview(fitz.JM_new_bbox_device_Device):
        def stroke_path(self, ctx, path, stroke, ctm, *args):
            # Ignore only thin preview outlines / crosses. The matrix norm
            # bounds pen scale even for an anisotropic appearance transform.
            if stroke.linewidth * math.hypot(ctm.a, ctm.b, ctm.c, ctm.d) > 2:
                super().stroke_path(ctx, path, stroke, ctm, *args)

    ops = []
    dev = Preview(ops, False)
    try:
        mu.pdf_run_annot(annot.this, dev, mu.FzMatrix(), mu.FzCookie())
    finally:
        mu.fz_close_device(dev)
    if len(ops) * len(parts) > 250_000:
        return False
    unrotate = page.derotation_matrix
    for _, bounds in ops:
        box = fitz.Rect(bounds) * unrotate
        if not any(part.contains(box) for part in parts):
            return False
    return True


def incoming_areas(page):
    """Honor transparent pending redactions, including outlying QuadPoints."""
    for annot in page.annots(types=[fitz.PDF_ANNOT_REDACT]):
        outer = fitz.Rect(annot.rect)
        points = annot.vertices or ()
        if len(points) % 4:
            raise ExportValidationError(f"第 {page.number + 1} 页的原有涂黑批注不完整，请核对原件。")
        parts = []
        envelope = fitz.Rect()
        split = len(points) >= 8
        for start in range(0, len(points), 4):
            vertices = points[start:start + 4]
            xs, ys = zip(*vertices)
            if not all(math.isfinite(v) for v in (*xs, *ys)):
                raise ExportValidationError(f"第 {page.number + 1} 页的原有涂黑批注位置异常，请核对原件。")
            quad = fitz.Rect(min(xs), min(ys), max(xs), max(ys))
            parts.append(quad)
            envelope |= quad
            split = split and len(set(vertices)) == 4 and len(set(xs)) == len(set(ys)) == 2
        # A line-wrapped selection has one /Rect around multiple text runs.
        # Keep the envelope on conflicting, incomplete or oblique geometry.
        if split and envelope == outer and _preview_fits_parts(page, annot, parts):
            yield from parts
        else:
            yield outer
            yield from (part for part in parts if not outer.contains(part))


def _footprint(path):
    box = fitz.Rect(path["rect"])
    if "s" in path["type"]:
        radius = max(0.25, path["width"] * 0.5)
        box += (-radius, -radius, radius, radius)
    return box


def _touches(path, box, masks, paper):
    if not _overlap(box, masks):
        return False
    items = path["items"]
    # A uniform page background carries no drawing within a selected word.
    if (path["type"] == "f" and len(items) == 1 and items[0][0] == "re"
            and path.get("fill") and path.get("fill_opacity") == 1 and box.contains(paper)):
        return False
    if path["type"] != "s" or path.get("closePath") or not items:
        return True
    # A grid is often one compound path. Test individual ruled lines and
    # hollow cell frames before concluding a mark cuts across the grid.
    r = max(0.25, path["width"] * 0.5)
    for item in items:
        if item[0] == "l":
            line = fitz.Rect(item[1], item[2]).normalize() + (-r, -r, r, r)
            if _overlap(line, masks):
                return True
        elif item[0] == "re":
            outside = fitz.Rect(item[1]) + (-r, -r, r, r)
            inside = fitz.Rect(item[1]) + (r, r, -r, -r)
            if any(outside.intersects(m) and not inside.contains(m) for m in masks):
                return True
        else:
            return True
    return False


def _drawings(page, masks):
    paths = []
    for path in page.get_cdrawings(extended=True):
        if path["type"] == "clip":
            # A seal can itself be a clip applied to a solid color layer.
            items = path["items"]
            if (len(items) != 1 or items[0][0] != "re") and _overlap(path["scissor"], masks):
                return None
        elif path["type"] != "group":
            paths.append(path)
    return paths


def _oblique_image_touched(page, masks):
    """Avoid blanking adjacent pixels in a rotated or sheared image.

    MuPDF erases the bounding rectangle of a mask mapped back into image
    space. Only axis-aligned transforms (including reflections and quarter
    turns) keep that rectangle exact. The unit image maps to PDF points,
    so tolerate only 0.0001 pt of off-axis drift across the *whole* image.
    """
    remaining = 2_000_000
    for image in page.get_image_info():
        a, b, c, d, _, _ = image["transform"]
        if max(abs(b), abs(c)) <= 0.0001 or max(abs(a), abs(d)) <= 0.0001:
            continue
        remaining -= len(masks)
        if remaining < 0 or _overlap(image["bbox"], masks):
            return True
    return False


def graphics_mode(page, masks):
    """Return a safe MuPDF graphics flag or None for single-page reconstruction."""
    normal = fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED
    if next(page.annots(types=[fitz.PDF_ANNOT_REDACT]), None) is not None:
        # A previously requested redaction can have a separate visual overlay
        # and its own graphics settings. Apply it together with our masks.
        return None
    if not masks:
        return normal
    doc = page.parent
    # Hidden optional content is absent from get_cdrawings and can otherwise
    # be made visible again after a reviewer changes the layer selection.
    if doc.xref_get_key(doc.pdf_catalog(), "OCProperties")[0] != "null":
        return None
    if _oblique_image_touched(page, masks):
        return None
    paths = _drawings(page, masks)
    if paths is None or sum(len(p["items"]) for p in paths) * len(masks) > 2_000_000:
        return None
    selected = set()
    paper = page.rect
    for path in paths:
        box = _footprint(path)
        if not _touches(path, box, masks, paper):
            continue
        if not any(m.contains(box) for m in masks):
            return None
        selected.add(path["seqno"])
        if path["type"] == "fs":
            selected.add(path["seqno"] + 1)
    if not selected:
        return normal
    # Never rely on a form's clip to remove paths inside a reusable resource.
    if page.get_xobjects():
        return None
    # Even a nearby, visually disjoint stroke could be removed on touch.
    # Use the engine's conservative stroke bounds for this second check.
    for seq, (kind, box) in enumerate(page.get_bboxlog()):
        if kind in ("fill-path", "stroke-path") and seq not in selected and _overlap(box, masks):
            return None
    return fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED


def rebuild_page(page, items, redaction, *, covers=(), rotation=0):
    """Replace only this export page's contents/resources, never shared streams."""
    if page.first_widget is not None:
        raise ExportValidationError(
            f"第 {page.number + 1} 页的图形无法安全分离，表单值可能丢失。请先核对表单，再选择纯图导出。"
        )
    from .pdf_sanitize import render_for_raster

    # A rotated scan is sampled on a different pixel grid if first drawn at
    # angle zero. Render the untouched view, including /NoRotate appearances,
    # then counter-rotate the PDF placement, never the captured pixels.
    doc = page.parent
    if redaction.source is doc:
        if rotation:
            page.set_rotation(rotation)
        source = page
    else:
        source = redaction.source[page.number]
    if source.rotation != rotation or source.cropbox != page.cropbox or source.mediabox != page.mediabox:
        raise ExportValidationError("工作副本的页面方向或范围已变化，请重新核对遮罩。")
    pix, scale = render_for_raster(source, 180)
    redaction.paint_raster(source, pix, scale, items=items)
    if page.rotation:
        page.set_rotation(0)
    # Keep the page xref, media box and TOC destinations. Directly replace its
    # references rather than editing a resource dictionary shared by other pages.
    doc.xref_set_key(page.xref, "Contents", "null")
    doc.xref_set_key(page.xref, "Resources", "<<>>")
    page.insert_image(page.rect, pixmap=pix, keep_proportion=False, rotate=rotation)
    reason = "为保留原有覆盖效果并移除底层原文" if covers else "为清除遮罩内的图形"
    redaction.issues[page.number + 1].add(reason + "，本页已转为图片，不能选字，请核对版面")


def release_inherited_resources(document):
    """Prevent /Pages from retaining discarded images, soft masks and forms.

    A separate branch of the page tree may share the same resources without
    painting them. Resolve inheritance for all leaves before detaching any
    ancestor. The mandatory clean, non-incremental save then prunes unused
    objects per page without removing resources in use on a sibling.
    """
    mu = fitz.mupdf
    pdf = mu.PdfDocument(document.this)
    ancestors = {}
    seen = set()
    for index in range(len(document)):
        node = mu.pdf_lookup_page_obj(pdf, index)
        while not mu.pdf_is_null(node := mu.pdf_dict_gets(node, "Parent")):
            key = mu.pdf_to_num(node)
            if not key:
                raise ExportValidationError("页面资源无法安全分离，请改用纯图导出。")
            if key in seen:
                break
            seen.add(key)
            if not mu.pdf_is_null(mu.pdf_dict_gets(node, "Resources")):
                ancestors[key] = node
    if not ancestors:
        return
    for index in range(len(document)):
        node = mu.pdf_lookup_page_obj(pdf, index)
        if mu.pdf_is_null(mu.pdf_dict_gets(node, "Resources")):
            inherited = mu.pdf_dict_gets_inheritable(node, "Resources")
            if not mu.pdf_is_null(inherited):
                mu.pdf_dict_puts(node, "Resources", inherited)
    for node in ancestors.values():
        mu.pdf_dict_dels(node, "Resources")


def verify_vectors(page, masks, fill):
    """On reopen, only our exact opaque fills may overlap the protected areas."""
    pending = iter(masks)
    expected = next(pending, None)
    paper = page.rect * page.derotation_matrix
    paths = _drawings(page, masks)
    if paths is None:
        raise ExportValidationError(f"第 {page.number + 1} 页遮罩内仍有复杂图形，请改用纯图导出。")
    for path in paths:
        box = _footprint(path)
        if (expected is not None and path["type"] == "f" and len(path["items"]) == 1
                and path["items"][0][0] == "re" and path.get("fill_opacity") == 1
                and all(abs(a - b) < 0.01 for a, b in zip(box, expected))
                and path["fill"] and len(path["fill"]) == len(fill)
                and all(abs(a - b) < 0.001 for a, b in zip(path["fill"], fill))):
            expected = next(pending, None)
        elif _touches(path, box, masks, paper):
            raise ExportValidationError(f"第 {page.number + 1} 页遮罩内仍有原图形，请改用纯图导出。")
    if expected is not None:
        raise ExportValidationError(f"第 {page.number + 1} 页无法核对遮罩图形，请改用纯图导出。")
