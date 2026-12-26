# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Reopened PDF checks for cropped originals, rotation, labels and raster output."""

from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.export_transaction import save_verified_pdf, ExportValidationError
from privacyguard.utils.pdf_bounds import clear_crop_margins
from privacyguard.utils.pdf_inventory import inventory_pdf
from privacyguard.utils.pdf_redaction import PdfRedaction
from privacyguard.utils.pdf_regions import copy_visible_pdf_region
from privacyguard.utils.pdf_sanitize import prepare_pdf_output
from privacyguard.utils.pdf_text_integrity import glyphs, retained_glyphs, same_positions


def add_page(doc, angle, offset):
    x, y = offset
    p = doc.new_page(width=410, height=500)
    p.set_mediabox((x, y, x + 410, y + 500))
    p.insert_text((45, 40), "TRIMMED-OUTSIDE")
    p.insert_text((74, 218), "SECRET", fontsize=14)
    p.insert_text((74, 310), "VISIBLE-NEIGHBOR", fontsize=14)
    p.set_cropbox((x + 42, 112, x + 367, 430))
    p.set_rotation(angle)
    return p


def selection(p, label="甲"):
    r = p.search_for("SECRET")[0] * p.rotation_matrix
    return {p.number: {"manual": [{"rect": QRectF(r.x0, r.y0, r.width, r.height), "replace_text": label}], "ocr": []}}


def trace(page):
    return "".join(chr(c[0]) for span in page.get_texttrace() for c in span["chars"])


class VisibleExportTests(unittest.TestCase):
    def test_all_edges_and_rotations_in_sanitize_and_extract(self):
        for offset, angle in product(((0, 0), (-100, -200), (12, 8)), (0, 90, 180, 270)):
            with self.subTest(offset=offset, angle=angle), fitz.open() as doc, fitz.open() as out:
                p = add_page(doc, angle, offset)
                before = p.get_pixmap().samples
                t = out.new_page(width=p.rect.width, height=p.rect.height)
                copy_visible_pdf_region(t, t.rect, doc, 0, p.rect)
                self.assertEqual(t.get_pixmap().samples, before)
                self.assertNotIn("TRIMMED", trace(t))
                self.assertIn("VISIBLE-NEIGHBOR", t.get_text())
                self.assertEqual(inventory_pdf(doc)["crop"], 1)
                self.assertIn("TRIMMED", trace(p))
                clear_crop_margins(p)
                self.assertNotIn("TRIMMED", trace(p))
                self.assertEqual(p.rotation, angle)
                self.assertEqual(p.get_pixmap().samples, before)
                self.assertEqual(inventory_pdf(doc)["crop"], 0)

    def test_clipped_image_pixels_are_removed_from_extracted_resource(self):
        with fitz.open() as src, fitz.open() as out:
            page = src.new_page(width=320, height=400)
            img = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 320, 400), False)
            img.clear_with(255)
            img.set_rect((0, 0, 100, 38), (255, 0, 0))
            img.set_rect((60, 100, 90, 130), (0, 0, 0))
            page.insert_image(page.rect, pixmap=img)
            page.set_cropbox((24, 54, 299, 382))
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            copy_visible_pdf_region(new, new.rect, src, 0, page.rect)
            prepare_pdf_output(src, "sanitize")
            for doc in (src, out):
                with fitz.open(stream=doc.tobytes(clean=True, deflate=True, garbage=2), filetype="pdf") as saved:
                    seen = False
                    for xref in range(1, saved.xref_length()):
                        if saved.xref_get_key(xref, "Subtype")[1] == "/Image":
                            pixels = fitz.Pixmap(saved, xref)
                            self.assertNotEqual(pixels.pixel(25, 25), (255, 0, 0))
                            self.assertEqual(pixels.pixel(75, 110), (0, 0, 0))
                            seen = True
                    self.assertTrue(seen)

    def round_trip(self, policy, angle, label="甲", warn=False):
        with TemporaryDirectory() as tmp, fitz.open() as src:
            p = add_page(src, angle, (-10, 15))
            masks = selection(p, label)
            review = PdfRedaction(src, masks, (0, 0, 0), policy)
            work = fitz.open(stream=src.tobytes(), filetype="pdf")
            path = Path(tmp) / "result.pdf"
            with work:
                if policy != "raster":
                    review.apply_vector(work)
                export = prepare_pdf_output(work, policy, redaction=review)
                try:
                    pages = []
                    count = save_verified_pdf(
                        export,
                        path,
                        {"garbage": 2, "clean": True, "deflate": True},
                        masks,
                        policy=policy,
                        redaction=review,
                        confirm_text_warnings=lambda ns: pages.extend(ns) or True,
                    )
                finally:
                    if export is not work:
                        export.close()
            self.assertEqual(count, 1)
            self.assertEqual(pages, [1] if warn else [], review.report())
            self.assertNotIn("SECRET", review.report())
            self.assertIn("SECRET", p.get_text())
            with fitz.open(path) as saved:
                q = saved[0]
                self.assertNotIn("SECRET", trace(q))
                area = fitz.Rect(masks[0]["manual"][0]["rect"].getCoords())
                pix = q.get_pixmap(matrix=fitz.Matrix(2, 2), clip=area, alpha=False)
                self.assertGreater(pix.samples.count(b"\x00"), len(pix.samples) * 0.45)
                if policy == "raster":
                    self.assertFalse(q.get_text() or q.get_fonts())
                    self.assertEqual(len(q.get_images()), 1)
                else:
                    self.assertEqual(q.rotation, angle)
                    self.assertIn("VISIBLE-NEIGHBOR", q.get_text())
                    self.assertEqual("TRIMMED" in trace(q), policy == "preserve")
                    if not warn and label:
                        self.assertEqual(q.get_text().count(label), 1)

    def test_three_outputs_at_every_rotation(self):
        for policy, angle in product(("preserve", "sanitize", "raster"), (0, 90, 180, 270)):
            with self.subTest(policy=policy, angle=angle):
                self.round_trip(policy, angle)

    def test_pure_mask_and_unavailable_glyph(self):
        for policy in ("preserve", "raster"):
            self.round_trip(policy, 270, label="")
            self.round_trip(policy, 90, label="\U00020bb7", warn=True)

    def test_failed_or_silent_write_gets_a_page_specific_warning(self):
        original = fitz.Page.insert_text
        for policy, behavior in product(("preserve", "raster"), ("fail", "zero", "silent")):

            def insert(page, point, text, *args, **kwargs):
                if text == "甲":
                    if behavior == "fail":
                        raise RuntimeError("PRIVATE_INPUT")
                    return 1 if behavior == "silent" else 0
                return original(page, point, text, *args, **kwargs)

            with self.subTest(policy=policy, behavior=behavior), patch.object(fitz.Page, "insert_text", insert):
                self.round_trip(policy, 0, warn=True)

    def test_nested_form_font_does_not_corrupt_chinese_replacements(self):
        # Cropping composes a page from PDF form objects. Their font resource
        # names are not visible in the new page's own content stream.
        for angle, policy in product((0, 90, 180, 270), ("preserve", "sanitize")):
            with self.subTest(angle=angle, policy=policy), fitz.open() as original, fitz.open() as work:
                src = original.new_page(width=360, height=240)
                src.insert_text((40, 110), "SECRET", fontsize=15)
                src.insert_text((40, 145), "旁文", fontsize=15, fontname="china-s")
                p = work.new_page(width=360, height=240)
                p.show_pdf_page(p.rect, original, 0)
                p.set_rotation(angle)
                job = PdfRedaction(work, selection(p), (0, 0, 0), policy)
                job.apply_vector(work)
                prepare_pdf_output(work, policy)
                with fitz.open(stream=work.tobytes(garbage=3, deflate=True, clean=True), filetype="pdf") as saved:
                    result = saved[0]
                    self.assertEqual(result.rotation, angle)
                    self.assertEqual(result.get_text().count("甲"), 1)
                    self.assertIn("旁文", result.get_text())
                    self.assertNotIn("SECRET", result.get_text())
                    self.assertFalse(job.warnings([]))

    def test_rotation_restores_on_failure(self):
        with fitz.open() as doc:
            p = add_page(doc, 270, (0, 0))
            job = PdfRedaction(doc, selection(p), (0, 0, 0), "preserve")
            with patch("privacyguard.utils.pdf_redaction.remove_pdf_content", return_value=False):
                with self.assertRaises(ExportValidationError):
                    job.apply_vector(doc)
            self.assertEqual(doc[0].rotation, 270)

    def test_neighbor_comparison_ignores_stream_order_but_detects_missing_glyph(self):
        with fitz.open() as doc:
            page = add_page(doc, 0, (0, 0))
            keep = list(retained_glyphs(glyphs(page), page.search_for("SECRET")))
            self.assertEqual("".join(t for t, _, _ in keep), "VISIBLE-NEIGHBOR")
            self.assertTrue(same_positions(keep, reversed(keep)))
            self.assertFalse(same_positions(keep, keep[1:], allow_extra=True))

    def test_raster_never_publishes_overlay_or_original(self):
        with fitz.open() as doc:
            p = add_page(doc, 0, (0, 0))
            job = PdfRedaction(doc, selection(p), (0, 0, 0), "raster")
            with self.assertRaises(ValueError):
                job.apply_vector(doc)
            with self.assertRaises(ExportValidationError):
                job.check_page(p, [])
