# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Vector region copying without retaining content hidden behind a clip path."""

from dataclasses import dataclass
from math import isfinite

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


def _clip_line(line, clip):
    """Trim slight contact at *outer* edges, never splice characters inside a line."""
    chars = [ch for span in line["spans"] for ch in span["chars"]]
    text = "".join(ch["c"] for ch in chars)
    if (not text.strip() or line.get("wmode") or tuple(line.get("dir", ())) != (1, 0)
            or len(chars) != len(text)):
        return text, text, False, False
    # A grazing edge covers less than a fifth of the glyph. Require a separate
    # character to be at least halfway inside on both axes before changing text.
    edges = []
    strong = False
    skim = True
    for ch in chars:
        if ch["c"].isspace():
            edges.append(True)
            continue
        box = fitz.Rect(ch["bbox"])
        if (box.is_empty or box.is_infinite or box.width > box.height * 1.6
                or not all(isfinite(v) for v in box)):
            return text, text, False, False
        inside = clip & box
        dx, dy = inside.width / box.width, inside.height / box.height
        strong |= min(dx, dy) >= 0.5
        skim &= dy < 0.2
        edges.append(dx < 0.2)
    if not strong:
        return text, text, False, skim
    left, right = 0, len(text)
    while left < right and edges[left]:
        left += 1
    while right > left and edges[right - 1]:
        right -= 1
    if not text[:left].strip():
        left = 0
    if not text[right:].strip():
        right = len(text)
    return text, text[left:right], True, False


def region_prompt_text(page, display_clip):
    """Return editable text for a hand selection, leaving the actual mask unchanged."""
    # cp67: get_text(clip=) 吃未旋转坐标；旋转页需把 display 框选坐标反变换。
    clip = (display_clip * page.derotation_matrix).normalize() if page.rotation else display_clip
    text_page = page.get_textpage(clip=clip, flags=fitz.TEXTFLAGS_TEXT)
    original = text_page.extractText().strip()
    if len(original) < 2 or len(original) > 8192:
        return original
    try:
        rows = [_clip_line(line, clip)
                for block in text_page.extractRAWDICT()["blocks"]
                for line in block.get("lines", ())]
        if ("\n".join(row[0] for row in rows).strip() != original
                or not any(row[2] for row in rows)):
            return original
        left, right = 0, len(rows)
        while left < right and rows[left][3]:
            left += 1
        while right > left and rows[right - 1][3]:
            right -= 1
        return "\n".join(row[1] for row in rows[left:right]).strip() or original
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RuntimeError, OverflowError):
        # Text was readable, but its individual positions could not be trusted.
        return original


def copy_visible_pdf_region(target_page, target_rect, source_doc, page_number, display_clip):
    """Remove excluded content in an isolated copy before grafting its resources.

    show_pdf_page(clip=...) alone hides, but does not remove, original streams.
    Compact and reopen before grafting so even unused image/text streams are gone.
    """
    from .pdf_source_covers import copy_protected_clip
    source = source_doc[page_number]
    visible = fitz.Rect(display_clip) & source.rect
    if visible.is_empty or visible.is_infinite:
        raise ValueError("Empty PDF region")
    if copy_protected_clip(target_page, target_rect, source, visible):
        return
    with fitz.open() as isolated:
        isolated.insert_pdf(source_doc, from_page=page_number, to_page=page_number,
                            links=False, annots=False, widgets=False)
        page = isolated[0]
        rotation = page.rotation
        keep = (visible * page.derotation_matrix).normalize()
        # Graft from an unrotated source, then explicitly restore the display
        # orientation. The clip and redactions must use the same coordinates.
        if rotation:
            page.set_rotation(0)
        from .pdf_bounds import retain_region
        retain_region(page, keep)
        with fitz.open(stream=isolated.tobytes(garbage=2, clean=True, deflate=True),
                       filetype="pdf") as clean:
            if clean[0].get_contents():
                target_page.show_pdf_page(target_rect, clean, 0, rotate=-rotation)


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
