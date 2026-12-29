# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Page-local bridge between graphic detection and original-page review."""

import math

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.pdf_hits import grouped_parts, token
from .ink_candidates import PrintedField, is_signature_label, seal_candidates, signature_candidates


def native_labels(page, page_dict):
    """Use the page owner's text extraction. Retain only short visible labels."""
    rotation = page.rotation_matrix
    result = []
    for block in page_dict.get("blocks", ()):
        for line in block.get("lines", ()):
            text = "".join(span.get("text", "") for span in line.get("spans", ())
                           if span.get("alpha", 255) != 0)
            if not is_signature_label(text):
                continue
            bounds = (fitz.Rect(line["bbox"]) * rotation) & page.rect
            if bounds.is_empty:
                continue
            dx, dy = line.get("dir", (1, 0))
            angle = math.degrees(math.atan2(dy, dx)) + page.rotation
            turn = round(angle / 90) * 90
            if abs(angle - turn) <= 12:
                result.append(PrintedField(QRectF(bounds.x0, bounds.y0, bounds.width, bounds.height),
                                           turn % 360))
    return result


def mark_proposals(image, scale, bounds, origin, existing, *, signatures=False, lines=(),
                   engine=None, on_issue=None):
    """Return only location data. A proposal must never become an automatic mask."""
    if signatures:
        boxes = signature_candidates(image, scale, page_origin=origin, existing=existing,
                                     lines=lines, ocr_engine=engine, on_issue=on_issue)
        rule, hint = "手写签名", "请核对笔迹两端和相邻的印刷文字"
    else:
        boxes = seal_candidates(image, scale, page_origin=origin, existing=existing, on_issue=on_issue)
        rule, hint = "淡色印章", "请核对外圈是否完整，有无邻近正文"
    results = []
    for box in boxes:
        rect = box.intersected(bounds)
        if not rect.isValid() or not all(map(math.isfinite, rect.getCoords())):
            raise ValueError("印章或签字位置无效")
        group = "ink-" + token(rule, tuple(round(v, 4) for v in rect.getRect()))
        results.extend(grouped_parts([rect], "", group, rule=rule, rule_id=token(rule),
                                     origin="ink", action="scan", kind="quick",
                                     status="suggested", review_hint=hint))
    return results
