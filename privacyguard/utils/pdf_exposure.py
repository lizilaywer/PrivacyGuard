# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Detect data that can survive a visually successful PDF blackout."""
import re

from .export_transaction import ExportValidationError
from .export_validation import _hit_rect
from .pdf_structure import reachable_pdf_xrefs

_ALT = re.compile(rb"/(?:ActualText|Alt)(?=[\s/<>\[\]()%]|$)")
_ESCAPE = re.compile(rb"#([0-9a-fA-F]{2})")
_FORM = "遮罩与可填写表单重叠。保留表单会带出字段值，请核对后使用纯图导出。"
_TAG = "文档结构中有独立的替代文字，遮罩无法同时清理这些副本。请核对后使用纯图导出。"


def has_inline_alternatives(page):
    """Marked content may contain the original text beside an empty BDC…EMC."""
    doc = page.parent
    refs = dict.fromkeys(page.get_contents())
    refs.update(dict.fromkeys(row[0] for row in page.get_xobjects()))
    budget = 16 * 1024 * 1024
    for ref in refs:
        raw = doc.xref_stream(ref)
        if not raw:
            continue
        budget -= len(raw)
        if budget < 0:
            return True
        if b"#" in raw:
            raw = _ESCAPE.sub(lambda m: bytes((int(m[1], 16),)), raw)
        if _ALT.search(raw):
            return True
    return False


def has_external_alternatives(doc):
    """Object dictionaries are separate from inline page/Form content."""
    return any(_ALT.search(doc.xref_object(ref).encode("utf8")) for ref in reachable_pdf_xrefs(doc))


def _touches_form(page, areas):
    return any(any(widget.rect.intersects(area) for area in areas) for widget in page.widgets())


def raster_reason(doc, masks, counts):
    """Select the safe existing export option before starting a costly edit."""
    for index, entry in masks.items():
        hits = entry.get("ocr", []) + entry.get("manual", [])
        if not hits:
            continue
        if counts.get("alternate"):
            return _TAG
        if counts.get("forms"):
            page = doc[index]
            areas = [_hit_rect(hit) * page.derotation_matrix for hit in hits]
            if _touches_form(page, areas):
                return _FORM
    return ""


def require_separable(page, areas):
    if areas and _touches_form(page, areas):
        raise ExportValidationError(_FORM)


def verify_structure(doc):
    if has_external_alternatives(doc):
        raise ExportValidationError(_TAG)
