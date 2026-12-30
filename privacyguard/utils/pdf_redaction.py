# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Render and check redaction layers only in the disposable export copy."""

from collections import defaultdict
import hashlib
import math

import fitz

from .export_transaction import ExportValidationError
from .export_validation import _hit_rect
from .helpers_pdf import compute_replace_text_fontsize
from .pdf_hits import reading_turn, value
from .pdf_source_covers import cover_regions, remove_covered_links, render_visible
from .pdf_exposure import has_inline_alternatives, require_separable, verify_structure
from .pdf_structure import PDF_ENGINE_ERRORS
from .pdf_text_integrity import glyphs, retained_glyphs, same_positions, remove_pdf_content
from .pdf_vector_guard import graphics_mode, incoming_areas, rebuild_page, release_inherited_resources, verify_vectors


class WarningPages(tuple):
    """Keep the page-number callback compatible and carry text-free reasons."""

    def __new__(cls, pages, reasons):
        result = super().__new__(cls, pages)
        result.reasons = reasons
        return result


class PdfRedaction:
    """A single export. Keep only counts, page numbers and image digests."""

    def __init__(self, source, masks, fill, policy):
        self.source = source
        self.masks = masks
        self.fill = fill
        self.policy = policy
        self.issues = defaultdict(set)
        self.raster_digests = {}
        self._font = None

    def warnings(self, extra):
        for number in extra:
            self.issues[number].add("框内文字与预期不符，可能仍有原文")
        for problems in self.issues.values():
            if any("未能写入" in s or "字体不支持" in s or "框太小" in s for s in problems):
                problems.discard("框内未读到完整替换文字，请核对成品")
                problems.discard("部分替换文字不可见，请核对遮罩")
                problems.discard("纯图替换文字未显示，仅保留遮罩")
        return WarningPages(sorted(self.issues), self.issues)

    def report(self):
        return "\n".join(f"第 {n} 页 · " + "、".join(sorted(self.issues[n])) for n in sorted(self.issues))

    def _areas(self, page, *, writing=False):
        entry = self.masks.get(page.number, {})
        # cp43: allow both legacy QRectF and named replacement records.
        masks = entry.get("ocr", []) + entry.get("manual", [])
        for item in masks:
            # cp67: display coordinates have to be derotated before mutation.
            area = _hit_rect(item) & page.rect
            if area.is_empty or area.is_infinite:
                raise ExportValidationError(f"第 {page.number + 1} 页有遮罩超出纸面，请检查后再保存。")
            pair = (area * page.derotation_matrix).normalize(), value(item, "replace_text") or ""
            # insert_text uses CCW in the *unrotated* page, whereas the canvas
            # displays the label clockwise after the PDF /Rotate transform.
            yield (*pair, (page.rotation-reading_turn(item)) % 360) if writing else pair

    def _label(self, page, rect, text, number, rotation=0):
        """cp65: same fitted width and 75% line height as the canvas."""
        if not text:
            return
        try:
            if self._font is None:
                self._font = fitz.Font("china-s")
            if any(ord(c) > 65535 or c in "\r\n\t" or not self._font.has_glyph(ord(c)) for c in text):
                self.issues[number].add("字体不支持部分替换字，相关位置仅遮罩")
                return
            w, h = (rect.height, rect.width) if rotation % 180 else (rect.width, rect.height)
            base = max(6.0, h * 0.75)
            length = fitz.get_text_length(text, fontname="china-s", fontsize=base)
            fs = compute_replace_text_fontsize(w, h, text, length)
            fs = min(fs, max(0.5, w - 1) * base / max(0.1, length), h * 0.8)
            if not math.isfinite(fs) or fs < 1.0:
                self.issues[number].add("框太小，部分替换文字未能写入，仅保留遮罩")
                return
            if fs < 4:
                self.issues[number].add("替换文字较小，请核对可读性")
            width = fitz.get_text_length(text, fontname="china-s", fontsize=fs)
            dx, dy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[rotation]
            origin = ((rect.x0 + rect.x1 - dx*width) / 2 - dy*fs*.35,
                      (rect.y0 + rect.y1 - dy*width) / 2 + dx*fs*.35)
            color = (1, 1, 1) if sum(self.fill) / 3 < 0.5 else (0, 0, 0)
            written = page.insert_text(origin, text, fontname="china-s", fontsize=fs, color=color,
                                       rotate=rotation, overlay=True)
            if not written or written < 0:
                self.issues[number].add("部分替换文字未能写入，请核对遮罩")
        except (OSError, ValueError, TypeError, OverflowError, *PDF_ENGINE_ERRORS):
            self.issues[number].add("部分替换文字未能写入，请核对遮罩")

    def _vector_labels(self, page, items, number):
        """A form's font alias is not valid in the parent page's stream.

        PyMuPDF may reuse a /china-s resource found *inside* a clipped PDF
        form. Put labels in their own resource scope when that name is taken,
        including a source using a different encoding under the same alias.
        """
        labels = [(rect, text, turn) for rect, text, turn in items if text]
        if not labels:
            return
        if not any(font[4] == "china-s" for font in page.get_fonts(full=True)):
            for rect, text, turn in labels:
                self._label(page, rect, text, number, turn)
            return
        with fitz.open() as overlay:
            layer = overlay.new_page(width=page.rect.width, height=page.rect.height)
            for rect, text, turn in labels:
                self._label(layer, rect, text, number, turn)
            if layer.get_contents():
                page.show_pdf_page(page.rect, overlay, 0, keep_proportion=False, overlay=True)

    def apply_vector(self, document, progress=None):
        """Never offer the temporary overlay used in raster mode as a PDF."""
        if self.policy == "raster":
            raise ValueError("纯图输出必须从独立原页渲染。")
        checked_structure = False
        for page in document:
            number = page.number + 1
            if progress:
                progress("正在写入脱敏遮罩…", number, len(document))
            items = list(self._areas(page, writing=True))
            angle = page.rotation
            covers = cover_regions(page)
            areas = [area for area, _, _ in items]
            if not checked_structure and (areas or covers or next(incoming_areas(page), None) is not None):
                verify_structure(document)
                checked_structure = True
            require_separable(page, areas)
            remove_covered_links(page, areas + covers)
            # Preserve /NoRotate appearances exactly as shown before editing
            # the disposable page in its unrotated coordinate system.
            rendered = render_visible(page, 180, unrotated=True) if angle and covers else None
            try:
                if angle:
                    page.set_rotation(0)
                inline = areas and has_inline_alternatives(page)
                graphics = None if covers or inline else graphics_mode(page, areas)
                if (areas or graphics is None) and document.xref_get_key(page.xref, "Thumb")[0] != "null":
                    document.xref_set_key(page.xref, "Thumb", "null")
                if graphics is None:
                    rebuild_page(page, items, self, covers=covers, rendered=rendered)
                # v37.3: drop annotation objects only after capturing visible
                # covers and applying every pending redaction.
                for annot in list(page.annots()):
                    page.delete_annot(annot)
                if graphics is None:
                    continue
                # cp39 / cp65: remove source pixels and characters first. Draw
                # all opaque fills before inserting any replacement labels.
                if not remove_pdf_content(page, areas, graphics=graphics):
                    raise ExportValidationError(f"第 {number} 页未能应用遮罩，未保存文件。")
                if areas and self._text_survived(page, areas):
                    # No label has been added yet. An interior character can
                    # only come from the source, even for an identical label.
                    rebuild_page(page, items, self)
                    self.issues[number].add("检测到遮罩下仍有原文，已按遮罩效果重建本页")
                    continue
                for rect, _, _ in items:
                    page.draw_rect(rect, fill=self.fill, color=None, width=0, overlay=True)
                self._vector_labels(page, items, number)
            finally:
                if angle:
                    page.set_rotation(angle)
        release_inherited_resources(document, self.raster_digests)

    @staticmethod
    def _text_survived(page, areas):
        chars = list(glyphs(page))
        outside = retained_glyphs(chars, areas, centers_only=True)
        return sum(1 for _ in outside) != len(chars)

    def paint_raster(self, page, pix, scale, *, items=None):
        """Copy only opaque mask pixels from a blank page into the rendered RGB image.

        Original content, including fonts, clipped images and XML, never enters
        the new PDF. Work in device pixels, rounding each protected area out.
        """
        items = list(self._areas(page, writing=True)) if items is None else items
        # An incoming unapplied redact annotation is also a request to hide.
        items = [(rect, "", 0) for rect in incoming_areas(page)] + items
        matrix = page.rotation_matrix * fitz.Matrix(scale, scale)
        color = tuple(round(255 * c) for c in self.fill)
        # As on the canvas and in vector output, a later graphical mask
        # must never cover a replacement label already approved by the user.
        for area, _, _ in items:
            bounds = (area * matrix).irect & pix.irect
            if bounds.is_empty or not pix.set_rect(bounds, color):
                raise ExportValidationError("纯图遮罩写入失败，请复核页面。")
        if any(text for _, text, _ in items):
            with fitz.open() as labels:
                size = page.rect * page.derotation_matrix
                label_page = labels.new_page(width=size.width, height=size.height)
                label_page.draw_rect(size + (-1, -1, 1, 1), fill=self.fill, color=None, width=0)
                for area, text, turn in items:
                    self._label(label_page, area, text, page.number + 1, turn)
                label_page.set_rotation(page.rotation)
                # Render only mask-sized patches. Each patch has its own solid
                # background; no antialiased portion can contain original ink.
                display = label_page.get_displaylist(annots=False)
                for area, text, _ in items:
                    if not text:
                        continue
                    bounds = (area * matrix).irect & pix.irect
                    patch = display.get_pixmap(
                        matrix=fitz.Matrix(scale, scale),
                        clip=area * page.rotation_matrix,
                        colorspace=fitz.csRGB,
                        alpha=False,
                    )
                    if not patch.width or not patch.height or patch.is_unicolor:
                        self.issues[page.number + 1].add("纯图替换文字未显示，仅保留遮罩")
                    pix.copy(patch, bounds)
        self.raster_digests[page.number] = hashlib.sha256(pix.samples_mv).digest()

    def check_page(self, page, areas):
        """Validate the reopened result, with no original strings in errors."""
        number = page.number + 1
        if self.policy == "raster" or page.number in self.raster_digests:
            images = page.get_images()
            if (len(images) != 1 or images[0][1] or page.get_fonts() or page.get_xobjects()
                    or page.get_cdrawings() or page.get_text().strip()):
                raise ExportValidationError("纯图页面包含额外对象或缺少成品图。")
            placements = page.get_image_info()
            bounds = page.rect * page.derotation_matrix
            transform = (bounds.width, 0, 0, bounds.height, 0, 0)
            if len(placements) != 1 or any(abs(a - b) > 0.01 for a, b in zip(placements[0]["transform"], transform)):
                raise ExportValidationError(f"第 {number} 页的成品图未覆盖完整页面。")
            pix = fitz.Pixmap(page.parent, images[0][0])
            if self.raster_digests.get(page.number) != hashlib.sha256(pix.samples_mv).digest():
                raise ExportValidationError(f"第 {number} 页与已遮罩的图像不一致。")
            return
        if not areas:
            return
        verify_vectors(page, [area for area, _ in self._areas(page)], self.fill)
        original = self.source[page.number]
        expected = retained_glyphs(glyphs(original), [r for r, _ in areas])
        if not same_positions(expected, glyphs(page), allow_extra=True):
            self.issues[number].add("遮罩外文字可能变化，建议改用纯图导出保留邻字")
        # Spot-check the interior of each opaque shape, with the last visible
        # layer and orientation of the saved file rather than the edit preview.
        display = page.get_displaylist(annots=False)
        import numpy as np

        target = np.asarray(self.fill) * 255
        for rect, text in areas:
            area = (rect * page.rotation_matrix) & page.rect
            if area.is_empty:
                raise ExportValidationError("成品遮罩超出页面，请检查后重新保存。")
            zoom = min(3.0, 320 / max(1, area.width), 160 / max(1, area.height))
            patch = display.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=area, colorspace=fitz.csRGB, alpha=False)
            if patch.width < 4 or patch.height < 4:
                self.issues[number].add("部分遮罩过窄，请放大核对")
                continue
            rgb = np.frombuffer(patch.samples_mv, dtype=np.uint8).reshape(patch.height, patch.width, 3)
            matches = np.max(np.abs(rgb[1:-1, 1:-1] - target), axis=2) < 10
            if matches.mean() < 0.45:
                self.issues[number].add("成品遮罩颜色或位置异常，请核对")
            elif text and matches.all():
                self.issues[number].add("部分替换文字不可见，请核对遮罩")
