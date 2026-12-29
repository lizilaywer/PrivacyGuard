# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Explicit PDF export policies; operate only on the redacted export copy."""
import math

import fitz

from .export_transaction import ExportValidationError
from .pdf_inventory import inventory_pdf
from .pdf_structure import reachable_pdf_xrefs

POLICIES = ("preserve", "sanitize", "raster")


def render_for_raster(page, dpi):
    """Keep the same size limits and original-pixel source in both raster paths."""
    scale = dpi / 72
    if not 72 <= dpi <= 240 or math.ceil(page.rect.width * scale) * math.ceil(page.rect.height * scale) > 24000000:
        raise ExportValidationError("页面超出纯图导出像素上限，请先拆分或裁剪页面。")
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False, annots=False)
    return pix, scale


def prepare_pdf_output(doc, policy="preserve", dpi=180, *, progress=None, redaction=None):
    if policy not in POLICIES:
        raise ExportValidationError("未知的 PDF 导出方式。")
    if policy == "preserve":
        return doc
    if policy == "raster":
        result = fitz.open()
        try:
            for page in doc:
                if progress:
                    progress("正在生成纯图页面…", page.number + 1, len(doc))
                # Do not import source objects into the output, even if the
                # corresponding content is currently clipped or hidden.
                pix, scale = render_for_raster(page, dpi)
                if redaction is not None:
                    redaction.paint_raster(page, pix, scale)
                output = result.new_page(width=page.rect.width, height=page.rect.height)
                output.insert_image(output.rect, pixmap=pix, keep_proportion=False)
            return result
        except BaseException:
            result.close()
            raise
    counts = inventory_pdf(doc)
    if any(counts[k] for k in ("forms", "layers", "structure", "objects", "invisible", "signatures")):
        raise ExportValidationError("存在表单、图层、隐藏文字、结构或签名等复杂内容，无法可靠执行保留文字净化。请选择纯图导出，或保留版式后自行复核附加内容。")
    toc = doc.get_toc(simple=True)
    if counts["crop"]:
        from .pdf_bounds import clear_crop_margins
        for page in doc:
            clear_crop_margins(page)
    doc.scrub(attached_files=True, clean_pages=False, embedded_files=True,
              hidden_text=False, javascript=False, metadata=True, redactions=False,
              remove_links=True, reset_fields=False, reset_responses=False,
              thumbnails=False, xml_metadata=False)
    # These scrub options would enumerate every xref slot. Clean metadata and
    # actions from the live objects instead, even in PDFs with sparse tables.
    doc.del_xml_metadata()
    doc.xref_set_key(-1, "Info", "null")
    for xref in reachable_pdf_xrefs(doc):
        if not doc.xref_object(xref).startswith("<<"):
            continue
        if doc.xref_get_key(xref, "S")[1] == "/JavaScript":
            doc.update_object(xref, "<<>>")
            continue
        if doc.xref_get_key(xref, "Type")[1] == "/Metadata":
            doc.update_object(xref, "<<>>")
            doc.update_stream(xref, b"", new=True)
            continue
        for key in ("A", "AA", "OpenAction", "JS", "Thumb", "PieceInfo", "Metadata"):
            if doc.xref_get_key(xref, key)[0] != "null":
                doc.xref_set_key(xref, key, "null")
    catalog = doc.pdf_catalog()
    for key in ("JavaScript", "EmbeddedFiles"):
        if doc.xref_get_key(catalog, "Names/" + key)[0] != "null":
            doc.xref_set_key(catalog, "Names/" + key, "null")
    if toc:
        doc.set_toc(toc)  # rebuild internal page destinations, never external actions
    return doc


def verify_pdf_policy(doc, policy):
    if policy == "preserve":
        return
    counts = inventory_pdf(doc)
    if any(counts.values()):
        raise ExportValidationError("隐藏内容处理后仍发现附加部件，导出已中止。")
    if policy == "sanitize":
        from .pdf_bounds import verify_visible_text
        for page in doc:
            verify_visible_text(page)
    if policy == "raster" and any(page.get_text().strip() for page in doc):
        raise ExportValidationError("纯图输出仍包含文字层，导出已中止。")
