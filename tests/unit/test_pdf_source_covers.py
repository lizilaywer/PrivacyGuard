# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Incoming covers must survive all page-output paths without a recoverable layer."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch as patch_method

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.export_transaction import ExportValidationError, save_verified_pdf
from privacyguard.utils.pdf_redaction import PdfRedaction
from privacyguard.utils.pdf_regions import copy_visible_pdf_region
from privacyguard.utils.pdf_sanitize import POLICIES, prepare_pdf_output

COVER = fitz.Rect(20, 19, 145, 54)
MANUAL = fitz.Rect(20, 75, 145, 110)


def sheet(doc, kind, turn=0, tone=0.0):
    page = doc.new_page(width=270, height=186)
    page.set_cropbox((11, 8, 259, 179))
    page.insert_text((27, 43), "HIDDEN-ORIGINAL", fontsize=12)
    page.insert_text((27, 99), "APP-PRIVATE", fontsize=12)
    page.insert_text((164, 44), "KEEP", fontsize=12)
    color = (tone,) * 3
    if kind == "square":
        annot = page.add_rect_annot(COVER)
        annot.set_colors(stroke=color, fill=color)
        annot.set_info(content="COMMENT-PRIVATE")
        annot.update()
    elif kind == "native":
        page.draw_rect(COVER, color=None, fill=color)
    elif kind == "patch":
        patch = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 36, 15), False)
        patch.clear_with(int(tone * 255))
        page.insert_image(COVER, pixmap=patch, keep_proportion=False)
    elif kind == "stroke":
        page.draw_line((20, 37), (145, 37), width=32, color=color)
    elif kind == "ink":
        annot = page.add_ink_annot([[(20, 37), (145, 37)]])
        annot.set_border(width=31)
        annot.set_colors(stroke=color)
        annot.update()
    elif kind == "pending":
        page.add_redact_annot(COVER, fill=False, cross_out=False)
    else:
        raise ValueError(kind)
    page.insert_link({"kind": fitz.LINK_URI, "from": COVER, "uri": "https://example.org/private"})
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(185, 30, 220, 56),
                      "uri": "https://example.org/keep"})
    page.set_rotation(turn)
    return page


def output(source, path, policy, masks, *, encrypted=False):
    job = PdfRedaction(source, masks, (0, 0, 0), policy)
    kwargs = (dict(user_pw="user", owner_pw="owner", encryption=fitz.PDF_ENCRYPT_AES_256)
              if encrypted else {})
    with fitz.open(stream=source.tobytes(), filetype="pdf") as work:
        if policy != "raster":
            job.apply_vector(work)
        result = prepare_pdf_output(work, policy, redaction=job)
        try:
            save_verified_pdf(result, path, kwargs, masks, policy=policy, redaction=job,
                              confirm_text_warnings=lambda pages: True)
        finally:
            if result is not work:
                result.close()
    return job


def clip_rgb(page, box):
    return page.get_pixmap(clip=box, alpha=False, annots=False).samples


class SourceCoverTests(unittest.TestCase):
    def test_solid_patch_hides_ocr_in_either_paint_order(self):
        from privacyguard.utils.pdf_source_covers import cover_regions

        with TemporaryDirectory() as tmp:
            for kind, after, angle in product(("image", "rectangle"), (False, True), range(0, 360, 90)):
                with self.subTest(kind=kind, after=after, angle=angle), fitz.open() as src:
                    page = src.new_page(width=240, height=180)
                    page.insert_text((31, 43), "PRIVATE-OCR", render_mode=3)
                    if kind == "rectangle":
                        page.draw_rect(COVER, color=None, fill=(0, 0, 0), overlay=not after)
                    else:
                        patch = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 30, 20), False)
                        patch.clear_with(0)
                        page.insert_image(COVER, pixmap=patch, keep_proportion=False, overlay=not after)
                    page.set_rotation(angle)
                    self.assertIn("PRIVATE-OCR", page.get_text())
                    self.assertTrue(cover_regions(page))
                    path = Path(tmp) / f"{kind}-{after}-{angle}.pdf"
                    output(src, path, "preserve", {})
                    with fitz.open(path) as doc:
                        self.assertFalse(doc[0].get_text() or doc[0].get_fonts())
                        scale = fitz.Matrix(2.5, 2.5)  # compare on the 180 dpi output grid
                        self.assertEqual(doc[0].get_pixmap(matrix=scale).digest, page.get_pixmap(matrix=scale).digest)

    def test_searchable_scans_do_not_trigger_patch_fallback(self):
        from privacyguard.utils.pdf_source_covers import cover_regions

        for kind, after in product(("scan", "bands", "transparent", "region"), (False, True)):
            with self.subTest(kind=kind, after=after), fitz.open() as src:
                page = src.new_page(width=240, height=180)
                page.insert_text((31, 43), "SEARCHABLE", render_mode=3)
                if kind == "transparent":
                    page.draw_rect(COVER, color=None, fill=(0, 1, 0), fill_opacity=.2, overlay=not after)
                else:
                    photo = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 240, 90), False)
                    photo.clear_with(255)
                    photo.set_rect((40, 32, 69, 43), (0,))
                    boxes = ((0, 0, 240, 90), (0, 90, 240, 180)) if kind == "bands" else (
                        COVER if kind == "region" else page.rect,)
                    for box in boxes:
                        page.insert_image(box, pixmap=photo, keep_proportion=False, overlay=not after)
                render = fitz.Page.get_pixmap
                with patch_method.object(fitz.Page, "get_pixmap", autospec=True, side_effect=render) as sample:
                    self.assertFalse(cover_regions(page))
                    self.assertEqual(sample.call_count, int(kind == "region"))
                self.assertIn("SEARCHABLE", page.get_text())

    def test_thin_hollow_seal_retains_text_but_solid_paint_is_protected(self):
        from privacyguard.utils.pdf_source_covers import cover_regions

        red, black = (.82, .06, .03), (0, 0, 0)
        with TemporaryDirectory() as tmp:
            for angle, kind in product(range(0, 360, 90), ("ring", "filled", "heavy", "dark", "pen")):
                with self.subTest(angle=angle, kind=kind), fitz.open() as src:
                    page = src.new_page(width=250, height=240)
                    page.insert_text((30, 115), "KEEP VISIBLE DOCUMENT TEXT", fontsize=12)
                    if kind == "pen":
                        page.draw_line((20, 114), (228, 115), color=red, width=5)
                    else:
                        page.draw_oval((63, 50, 210, 172), color=black if kind == "dark" else red,
                                       fill=red if kind == "filled" else None,
                                       width=20 if kind == "heavy" else 4)
                    page.set_rotation(angle)
                    self.assertEqual(bool(cover_regions(page)), kind != "ring")
                    if kind != "ring":
                        continue
                    path = Path(tmp) / f"stamp-{angle}.pdf"
                    job = output(src, path, "preserve", {})
                    self.assertFalse(job.raster_digests)
                    with fitz.open(path) as out:
                        self.assertIn("KEEP VISIBLE", out[0].get_text())
                        self.assertEqual(out[0].get_pixmap().digest, page.get_pixmap().digest)

    def test_text_behind_whole_scan_or_bands_is_not_published(self):
        with TemporaryDirectory() as tmp:
            for bands in (1, 4):
                with self.subTest(bands=bands), fitz.open() as src:
                    p = src.new_page(width=260, height=320)
                    p.insert_text((45, 139), "PREVIOUS-SECRET", fill_opacity=.18)
                    photo = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 46, 16), False)
                    photo.clear_with(224)
                    for band in range(bands):
                        y = 320 * band / bands
                        p.insert_image((0, y, 260, y + 320 / bands), pixmap=photo, keep_proportion=False)
                    p.set_rotation(90)
                    for mode in ("preserve", "sanitize"):
                        path = Path(tmp) / f"scan-{bands}-{mode}.pdf"
                        job = output(src, path, mode, {})
                        self.assertIn(0, job.raster_digests)
                        with fitz.open(path) as out:
                            self.assertFalse(out[0].get_text() or out[0].get_fonts())
                            self.assertEqual(out[0].get_pixmap().digest, p.get_pixmap().digest)
                    self.assertIn("PREVIOUS-SECRET", p.get_text())

    def test_rebuilt_scans_match_displayed_pixels_and_labels_for_every_rotation(self):
        # Bounds with a fractional device pixel expose one-pixel rotation errors.
        scale = fitz.Matrix(2.5, 2.5)
        with TemporaryDirectory() as tmp:
            for angle in range(0, 360, 90):
                with fitz.open() as src:
                    p = sheet(src, "square", angle)
                    p.set_rotation(0)
                    scan = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 181, 137), False)
                    scan.clear_with(255)
                    for x in range(3, 178, 5):
                        scan.set_rect((x, 1, x + 2, 136), (125, 32, 75))
                    p.insert_image(p.rect, pixmap=scan, overlay=False, keep_proportion=False)
                    p.set_rotation(angle)
                    visible = MANUAL * p.rotation_matrix
                    masks = {0: {"manual": [dict(rect=QRectF(visible.x0, visible.y0,
                                                            visible.width, visible.height),
                                                 replace_text="ALIAS", reading_turn=angle)]}}
                    before = p.get_pixmap(matrix=scale)
                    expected = None
                    for mode in ("raster", "preserve", "sanitize"):
                        with self.subTest(angle=angle, mode=mode):
                            path = Path(tmp) / f"{angle}-{mode}.pdf"
                            job = output(src, path, mode, masks)
                            with fitz.open(path) as saved:
                                page = saved[0]
                                self.assertEqual(page.rotation, 0 if mode == "raster" else angle)
                                self.assertEqual(page.rect, p.rect)
                                self.assertFalse(page.get_text())
                                pic = fitz.Pixmap(saved, page.get_images()[0][0])
                                if mode == "raster":
                                    expected = pic.digest
                                self.assertEqual(pic.digest, expected)
                                self.assertEqual(pic.irect, before.irect)
                                # Check the direction before modifying the decoded Pixmap.
                                job.check_page(page, [])
                                page.set_rotation((page.rotation + 90) % 360)
                                with self.assertRaises(ExportValidationError):
                                    job.check_page(page, [])
                                outside = (visible * scale).irect
                                pic.set_rect(outside, (0, 0, 0))
                                before.set_rect(outside, (0, 0, 0))
                                self.assertEqual(pic.digest, before.digest)

    def test_cannot_rebuild_against_a_different_crop_or_rotation(self):
        with fitz.open() as src:
            sheet(src, "square", 90)
            for change in ("crop", "turn"):
                with self.subTest(change=change), fitz.open(stream=src.tobytes(), filetype="pdf") as work:
                    if change == "crop":
                        work[0].set_cropbox((11, 8, 251, 174))
                    else:
                        work[0].set_rotation(270)
                    job = PdfRedaction(src, {}, (0, 0, 0), "preserve")
                    with self.assertRaisesRegex(ExportValidationError, "方向或范围"):
                        job.apply_vector(work)
                    self.assertFalse(job.raster_digests)
                    self.assertEqual(src[0].rotation, 90)
                    self.assertEqual(src[0].cropbox, fitz.Rect(11, 8, 259, 179))

    def test_original_and_application_covers(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "output.pdf"
            for kind, policy, angle in product(("square", "native", "ink", "stroke", "patch"), POLICIES, range(0, 360, 90)):
                with self.subTest(kind=kind, policy=policy, angle=angle), fitz.open() as src:
                    sheet(src, kind, angle)
                    src.new_page().insert_text((80, 82), "SELECTABLE")
                    rot = src[0].rotation_matrix
                    manual = MANUAL * rot
                    masks = {0: {"manual": [QRectF(manual.x0, manual.y0, manual.width, manual.height)]}}
                    job = output(src, path, policy, masks, encrypted=angle == 270)
                    self.assertIn("HIDDEN-ORIGINAL", src[0].get_text())
                    with fitz.open(path) as doc:
                        if doc.needs_pass:
                            self.assertGreater(doc.authenticate("user"), 0)
                        page = doc[0]
                        for box in (COVER, MANUAL):
                            self.assertEqual(max(clip_rgb(page, (box + (10, 10, -10, -10)) * rot)), 0)
                        self.assertLess(min(clip_rgb(page, fitz.Rect(160, 28, 210, 55) * rot)), 100)
                        self.assertFalse(page.get_text().strip() or page.get_fonts() or list(page.annots()))
                        self.assertIn(0, job.raster_digests)
                        self.assertEqual([link["uri"] for link in page.get_links()],
                                         ["https://example.org/keep"] if policy == "preserve" else [])
                        for xref in range(1, doc.xref_length()):
                            self.assertNotIn("COMMENT-PRIVATE", doc.xref_object(xref))
                            if doc.xref_is_stream(xref) and doc.xref_get_key(xref, "Subtype")[1] != "/Image":
                                stream = doc.xref_stream(xref).lower()
                                self.assertNotIn(b"hidden-original", stream)
                                self.assertNotIn(b"HIDDEN-ORIGINAL".hex().encode(), stream)
                        if policy != "raster":
                            self.assertIn("SELECTABLE", doc[1].get_text())
                            self.assertNotIn(1, job.raster_digests)

    def test_patch_over_scan_has_no_recoverable_photo(self):
        for policy in POLICIES:
            with self.subTest(policy=policy), TemporaryDirectory() as tmp, fitz.open() as src:
                page = src.new_page(width=220, height=150)
                scan = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 220, 150), False)
                scan.clear_with(255)
                scan.set_rect((30, 23, 135, 49), (40, 17, 199))
                page.insert_image(page.rect, pixmap=scan)
                patch = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 36, 15), False)
                patch.clear_with(0)
                page.insert_image(COVER, pixmap=patch, keep_proportion=False)
                path = Path(tmp) / "photo.pdf"
                output(src, path, policy, {})
                with fitz.open(path) as doc:
                    self.assertEqual(max(clip_rgb(doc[0], COVER + (5, 5, -5, -5))), 0)
                    images = [i for i in range(1, doc.xref_length())
                              if doc.xref_get_key(i, "Subtype")[1] == "/Image"]
                    self.assertEqual(len(images), 1)
                    self.assertNotIn(bytes((40, 17, 199)) * 12, fitz.Pixmap(doc, images[0]).samples)

    def test_widget_value_not_published_and_no_rotate_matches_preview(self):
        from privacyguard.utils.pdf_source_covers import render_visible

        for angle in range(0, 360, 90):
            with self.subTest(angle=angle), fitz.open() as src:
                p = sheet(src, "square", angle)
                annot = p.first_annot
                annot.set_flags(annot.flags | fitz.PDF_ANNOT_IS_NO_ROTATE)
                before = p.get_pixmap(annots=True, matrix=fitz.Matrix(2, 2))
                widget = fitz.Widget()
                widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                widget.field_name, widget.field_value = "sample", "FORM-PRIVATE"
                widget.rect = fitz.Rect(15, 118, 145, 159)
                p.add_widget(widget)
                after = render_visible(p, 144)[0]
                self.assertEqual(before.digest, after.digest)

    def test_pending_transparent_and_old_blackout_both_covered(self):
        with TemporaryDirectory() as tmp, fitz.open() as src:
            p = sheet(src, "square", 90)
            p.add_redact_annot(MANUAL, fill=False, cross_out=False)
            for policy in POLICIES:
                path = Path(tmp) / (policy + ".pdf")
                output(src, path, policy, {})
                with fitz.open(path) as doc:
                    for box in (COVER, MANUAL):
                        self.assertEqual(max(clip_rgb(doc[0], (box + (5, 5, -5, -5)) * p.rotation_matrix)), 0)

    def test_whiteout_without_added_masks(self):
        with TemporaryDirectory() as tmp:
            for kind, policy in product(("native", "square"), POLICIES):
                with self.subTest(kind=kind, policy=policy), fitz.open() as src:
                    sheet(src, kind, 90, tone=1)
                    path = Path(tmp) / "clean.pdf"
                    output(src, path, policy, {})
                    with fitz.open(path) as doc:
                        self.assertNotIn("HIDDEN", doc[0].get_text())
                        self.assertEqual(min(clip_rgb(doc[0], (COVER + (5, 5, -5, -5)) * src[0].rotation_matrix)), 255)

    def test_extract_and_crop_do_not_discard_old_covers(self):
        for kind, angle in product(("square", "native", "pending"), range(0, 360, 90)):
            with self.subTest(kind=kind, angle=angle), fitz.open() as src, fitz.open() as target:
                p = sheet(src, kind, angle)
                clip = fitz.Rect(10, 10, 218, 68) * p.rotation_matrix
                page = target.new_page(width=clip.width, height=clip.height)
                copy_visible_pdf_region(page, page.rect, src, 0, clip)
                roi = ((COVER + (8, 8, -8, -8)) * p.rotation_matrix) + (-clip.x0, -clip.y0, -clip.x0, -clip.y0)
                self.assertEqual(max(clip_rgb(page, roi)), 0)
                self.assertFalse(page.get_text().strip() or page.get_fonts())
                self.assertIn("HIDDEN", src[0].get_text())

    def test_extract_rotated_page_does_not_dirty_the_source(self):
        with fitz.open() as doc, fitz.open() as target:
            sheet(doc, "native", 270)
            with fitz.open(stream=doc.tobytes(), filetype="pdf") as src:
                page = target.new_page()
                with patch_method.object(fitz.Page, "set_rotation", side_effect=AssertionError):
                    copy_visible_pdf_region(page, page.rect, src, 0, src[0].rect)
                self.assertFalse(src.is_dirty)
