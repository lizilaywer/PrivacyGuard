# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Vector region copying without retaining content hidden behind a clip path."""

from dataclasses import dataclass

import fitz
from PyQt6.QtCore import QRectF


@dataclass(frozen=True)
class PdfRegionTarget:
    """The page and geometry on which an interactive selection was made."""

    document: object
    index: int
    entry: dict
    geometry: tuple

    @staticmethod
    def _geometry(page):
        return page.xref, page.rotation, tuple(page.rect), tuple(page.cropbox)

    @classmethod
    def capture(cls, document, page_data, index):
        if 0 <= index < len(document) and index in page_data:
            return cls(document, index, page_data[index], cls._geometry(document[index]))
        return None

    def resolve(self, document, page_data):
        if (document is self.document and not document.is_closed
                and page_data.get(self.index) is self.entry and self.index < len(document)
                and self._geometry(document[self.index]) == self.geometry):
            return self.entry
        return None


def copy_visible_pdf_region(target_page, target_rect, source_doc, page_number, display_clip):
    """Remove excluded content in an isolated copy before grafting its resources.

    show_pdf_page(clip=...) alone hides, but does not remove, original streams.
    Compact and reopen before grafting so even unused image/text streams are gone.
    """
    with fitz.open() as isolated:
        isolated.insert_pdf(source_doc, from_page=page_number, to_page=page_number,
                            links=False, annots=False, widgets=False)
        page = isolated[0]
        rotation = page.rotation
        visible = fitz.Rect(display_clip) & page.rect
        if visible.is_empty or visible.is_infinite:
            raise ValueError("Empty PDF region")
        keep = (visible * page.derotation_matrix).normalize()
        # Graft from an unrotated source, then explicitly restore the display
        # orientation. The clip and redactions must use the same coordinates.
        if rotation:
            page.set_rotation(0)
        bounds = page.rect
        keep &= bounds
        if keep.is_empty:
            raise ValueError("Empty PDF region")
        excluded = (
            fitz.Rect(bounds.x0, bounds.y0, bounds.x1, keep.y0),
            fitz.Rect(bounds.x0, keep.y1, bounds.x1, bounds.y1),
            fitz.Rect(bounds.x0, keep.y0, keep.x0, keep.y1),
            fitz.Rect(keep.x1, keep.y0, bounds.x1, keep.y1),
        )
        for rect in excluded:
            if not rect.is_empty:
                page.add_redact_annot(rect, fill=False)
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS,
                              graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
        with fitz.open(stream=isolated.tobytes(garbage=2, clean=True, deflate=True),
                       filetype="pdf") as clean:
            if clean[0].get_contents():
                target_page.show_pdf_page(target_rect, clean, 0, clip=keep, rotate=-rotation)


def crop_page_hits(entry, y_min, y_max, page_width, page_height):
    """Map existing display-coordinate masks onto the retained top/bottom strips."""
    y0 = max(0.0, min(float(y_min), page_height))
    y1 = max(0.0, min(float(y_max), page_height))
    strips = ((QRectF(0, 0, page_width, y0), 0.0),
              (QRectF(0, y1, page_width, page_height - y1), -(y1 - y0)))
    from .pdf_hits import grouped_parts, hit_groups, value, rect_of
    result = {"ocr": [], "manual": []}
    if (entry or {}).get("_pending"):
        result["_pending"] = []
    for kind in result:
        for group in hit_groups((entry or {}).get(kind, [])):
            pieces = []
            changed = False
            for item in group:
                rect = rect_of(item)
                if rect is None:
                    continue
                count = 0
                for strip, shift in strips:
                    clipped = rect.intersected(strip)
                    if clipped.isEmpty():
                        continue
                    count += 1
                    changed |= clipped != rect
                    clipped.translate(0, shift)
                    pieces.append(dict(item, rect=clipped) if isinstance(item, dict) else clipped)
                changed |= count != 1
            if not pieces:
                continue
            if len(pieces) == 1 and len(group) == 1 and not value(group[0], "group"):
                result[kind].extend(pieces)
                continue
            label = next((value(h, "replace_text") for h in group if value(h, "replace_text")), "")
            meta = {"review_hint": "截去后请核对剩余位置"} if changed else {}
            result[kind].extend(grouped_parts(pieces, label, value(group[0], "group"), **meta))
    return result
