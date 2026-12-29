# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A solid-looking preview is insufficient. Inspect reopened objects and pixels."""

from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.export_transaction import ExportValidationError, save_verified_pdf
from privacyguard.utils.pdf_redaction import PdfRedaction
from privacyguard.utils.pdf_sanitize import prepare_pdf_output


def marks(page):
    page.insert_text((25, 46), "KEEP")
    page.insert_text((89, 144), "PRIVATE")
    shape = page.new_shape()
    shape.draw_circle((115, 145), 42)
    shape.draw_polyline([(115, 122), (128, 164), (96, 139), (135, 139), (102, 164), (115, 122)])
    shape.finish(width=2.7, color=(0.8, 0.04, 0.04))
    shape.commit()
    page.draw_polyline([(205, 141), (246, 152), (232, 134), (219, 166), (270, 131)],
                       color=(0, 0, 0), width=2.7, closePath=False)


def masks(page, label=""):
    left = fitz.Rect(65, 97, 156, 189) * page.rotation_matrix
    right = fitz.Rect(197, 125, 268, 166) * page.rotation_matrix
    return {page.number: {"ocr": [dict(rect=QRectF(left.x0, left.y0, left.width, left.height),
                                        replace_text=label)],
                          "manual": [QRectF(right.x0, right.y0, right.width, right.height)]}}


def streams(doc):
    for i in range(1, doc.xref_length()):
        if doc.xref_is_stream(i) and doc.xref_get_key(i, "Subtype")[1] != "/Image":
            yield doc.xref_stream(i)


def image_at(page, matrix):
    """Use an actual PDF placement matrix, distinct from the page rotation."""
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 200, 100), False)
    pix.set_rect(pix.irect, (14, 151, 227))
    page.insert_image((0, 0, 200, 100), pixmap=pix)
    resource = page.get_images()[0][7]
    page.parent.update_stream(page.get_contents()[0], f"q {matrix} cm /{resource} Do Q".encode("ascii"))
    page.insert_text((277, 38), "KEEP")


class TestVectorGuard(unittest.TestCase):
    def save(self, source, policy, path, label="", *, password=False, accept=True):
        data = masks(source[0], label)
        job = PdfRedaction(source, data, (0, 0, 0), policy)
        kwargs = (dict(user_pw="user", owner_pw="owner", encryption=fitz.PDF_ENCRYPT_AES_256)
                  if password else {})
        with fitz.open(stream=source.tobytes(), filetype="pdf") as work:
            if policy != "raster":
                job.apply_vector(work)
            out = prepare_pdf_output(work, policy, redaction=job)
            try:
                done = save_verified_pdf(out, path, kwargs, data, policy=policy, redaction=job,
                                         confirm_text_warnings=lambda pages: accept)
                self.assertEqual(done, 2 if accept else None)
            finally:
                if out is not work:
                    out.close()
        return job

    def test_tilted_image_retains_pixels_around_masks(self):
        with TemporaryDirectory() as tmp:
            for angle, policy in product(range(0, 360, 90), ("preserve", "sanitize", "raster")):
                with self.subTest(angle=angle, policy=policy), fitz.open() as src:
                    path = Path(tmp) / f"tilted-{angle}-{policy}.pdf"
                    p = src.new_page(width=380, height=290)
                    image_at(p, "160 120 -60 80 65 45")
                    scale = fitz.Matrix(2.5, 2.5)
                    # Rebuilt pages are rendered before /Rotate is restored.
                    # Match the renderer's orientation for font antialiasing.
                    if policy == "raster":
                        p.set_rotation(angle)
                    reference = p.get_pixmap(matrix=scale)
                    p.set_rotation(angle)
                    job = self.save(src, policy, path)
                    self.assertIn(0, job.raster_digests)
                    if policy != "raster":
                        self.assertIn("转为图片", job.report())
                    with fitz.open(path) as saved:
                        output = saved[0]
                        self.assertEqual(output.rotation, 0 if policy == "raster" else angle)
                        if policy != "raster":
                            output.set_rotation(0)
                        result = output.get_pixmap(matrix=scale)
                        for rect, _ in job._areas(p):
                            box = (rect * p.rotation_matrix if policy == "raster" else rect) * scale
                            self.assertEqual(result.pixel(*map(int, (box.tl + box.br) / 2)), (0, 0, 0))
                            # Ignore antialiasing only at the requested boundary.
                            edge = (box + (-1, -1, 1, 1)).irect
                            reference.set_rect(edge, (0, 0, 0))
                            result.set_rect(edge, (0, 0, 0))
                        self.assertTrue(reference.samples == result.samples)

    def test_axis_aligned_or_unrelated_images_keep_text(self):
        matrices = ("200 0 0 100 15 95", "0 200 -100 0 165 45", "-200 0 0 -100 215 195",
                    "0 -200 100 0 65 245", "200 0.00001 0 100 15 95", "32 24 -12 16 300 55")
        with TemporaryDirectory() as tmp:
            for matrix in matrices:
                with self.subTest(matrix=matrix), fitz.open() as src:
                    image_at(src.new_page(width=380, height=290), matrix)
                    path = Path(tmp) / f"straight-{matrices.index(matrix)}.pdf"
                    job = self.save(src, "preserve", path)
                    self.assertFalse(job.raster_digests)
                    with fitz.open(path) as saved:
                        self.assertIn("KEEP", saved[0].get_text())

    def test_tilted_image_obeys_raster_pixel_limit(self):
        with fitz.open() as src:
            p = src.new_page(width=2400, height=2400)
            image_at(p, "200 0 40 100 5 2205")
            job = PdfRedaction(src, masks(p), (0, 0, 0), "preserve")
            with self.assertRaisesRegex(ExportValidationError, "像素上限"):
                job.apply_vector(src)

    def test_thick_strokes_removed_and_neighbors_retained(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "checked.pdf"
            for policy, angle in product(("preserve", "sanitize", "raster"), range(0, 360, 90)):
                with self.subTest(policy=policy, angle=angle), fitz.open() as src:
                    page = src.new_page(width=380, height=290)
                    marks(page)
                    page.draw_line((17, 230), (307, 230), color=(0, 0, 1), width=1)
                    page.set_cropbox((5, 3, 379, 289))
                    page.set_rotation(angle)
                    job = self.save(src, policy, path, password=angle == 90)
                    self.assertFalse(job.report())
                    self.assertEqual(len(page.get_cdrawings()), 3)
                    with fitz.open(path) as out:
                        if angle == 90:
                            self.assertTrue(out.authenticate("user"))
                        result = out[0]
                        self.assertNotIn("PRIVATE", result.get_text())
                        self.assertFalse(any(b"246 138" in s or b"73 145" in s for s in streams(out)))
                        strokes = [d for d in result.get_cdrawings() if d["type"] == "s"]
                        if policy == "raster":
                            self.assertFalse(strokes)
                        else:
                            self.assertIn("KEEP", result.get_text())
                            self.assertEqual(len(strokes), 1)
                            self.assertEqual(strokes[0]["color"], (0, 0, 1))
                        for area, _ in job._areas(page):
                            clip = (area + (2, 2, -2, -2)) * page.rotation_matrix
                            self.assertEqual(max(result.get_pixmap(clip=clip).samples), 0)

    def test_crossing_table_preserves_neighbors_only_affected_page_becomes_image(self):
        with TemporaryDirectory() as tmp, fitz.open() as src:
            page = src.new_page(width=380, height=290)
            marks(page)
            page.draw_line((10, 150), (345, 150), color=(0, 0, 1), width=2)
            page.set_cropbox((5, 3, 379, 289))
            page.set_rotation(270)
            expected = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5))
            src.new_page().insert_text((40, 60), "OTHER")
            src.set_toc([[1, "Keep this entry", 2]])
            for policy in ("preserve", "sanitize"):
                path = Path(tmp) / "cross.pdf"
                path.write_bytes(b"KEEP-PRIOR-OUTPUT")
                self.save(src, policy, path, accept=False)
                self.assertEqual(path.read_bytes(), b"KEEP-PRIOR-OUTPUT")
                job = self.save(src, policy, path, label="X", password=True)
                self.assertEqual(list(job.warnings(())), [1])
                self.assertIn("转为图片", job.report())
                self.assertNotIn("未读到", job.report())
                with fitz.open(path) as out:
                    self.assertTrue(out.authenticate("user"))
                    page = out[0]
                    self.assertFalse(page.get_cdrawings() or page.get_fonts() or page.get_xobjects())
                    self.assertIn("OTHER", out[1].get_text())
                    self.assertEqual(out.get_toc(), src.get_toc())
                    self.assertEqual(page.rotation, 270)
                    pix = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5))
                    self.assertEqual(pix.pixel(367, 865), expected.pixel(367, 865))
                    self.assertEqual(pix.pixel(367, 865), (0, 0, 255))
                    self.assertFalse(any(b"246 138" in s for s in streams(out)))

    def test_release_unused_inherited_form_without_corrupting_sibling(self):
        with TemporaryDirectory() as tmp, fitz.open() as src, fitz.open() as form:
            marks(form.new_page(width=380, height=290))
            page = src.new_page(width=380, height=290)
            page.show_pdf_page(page.rect, form, 0)
            page.set_cropbox((5, 3, 379, 289))
            page.insert_text((15, 280), "CLONE")
            parent = int(src.xref_get_key(page.xref, "Parent")[1].split()[0])
            src.xref_set_key(parent, "Resources", src.xref_get_key(page.xref, "Resources")[1])
            src.xref_set_key(page.xref, "Resources", "null")
            other = src.new_page()
            src.xref_set_key(other.xref, "Resources", "null")
            ref = src.get_new_xref()
            src.update_object(ref, "<<>>")
            src.update_stream(ref, b"BT /helv 14 Tf 40 500 Td (SIBLING) Tj ET")
            other.set_contents(ref)
            self.assertIn("SIBLING", other.get_text())
            path = Path(tmp) / "form.pdf"
            self.save(src, "preserve", path)
            with fitz.open(path) as out:
                self.assertIn("SIBLING", out[1].get_text())
                self.assertEqual(out[0].get_xobjects(), [])
                self.assertFalse(any(out.xref_get_key(i, "Subtype")[1] == "/Form"
                                     for i in range(1, out.xref_length())))
                self.assertFalse(any(b"246 138" in s for s in streams(out)))

    def test_hidden_layer_and_clipping_path_are_not_a_safe_overlay(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "hidden.pdf"
            for kind in ("layer", "clip", "annotation"):
                with self.subTest(kind=kind), fitz.open() as src:
                    page = src.new_page(width=380, height=290)
                    if kind == "layer":
                        oc = src.add_ocg("Invisible", on=False)
                        page.draw_circle((115, 145), 42, color=(1, 0, 0), width=2.7, oc=oc)
                    elif kind == "clip":
                        ref = src.get_new_xref()
                        src.update_object(ref, "<<>>")
                        src.update_stream(ref, b"q 73 145 m 115 188 l 145 145 l 115 120 l h W n "
                                               b"1 0 0 rg 0 0 380 290 re f Q")
                        page.set_contents(ref)
                    else:
                        marks(page)
                        page.add_redact_annot((17, 23, 57, 64))
                    job = self.save(src, "preserve", path)
                    self.assertIn(0, job.raster_digests)
                    with fitz.open(path) as saved:
                        self.assertFalse(any(b"73 145" in x for x in streams(saved)))
                        self.assertFalse(saved[0].get_cdrawings())
                        if kind == "annotation":
                            self.assertEqual(saved[0].get_pixmap().pixel(32, 40), (0, 0, 0))

    def test_table_grid_and_page_background_remain_selectable(self):
        with TemporaryDirectory() as tmp, fitz.open() as src:
            p = src.new_page(width=380, height=290)
            p.draw_rect(p.rect, color=None, fill=(1, 1, 1))
            shape = p.new_shape()
            for y in (50, 85, 204, 234):
                shape.draw_line((10, y), (365, y))
            shape.finish(closePath=False)
            shape.draw_rect((10, 85, 169, 204))
            shape.draw_rect((169, 85, 358, 204))
            shape.finish()
            shape.commit()
            p.insert_text((80, 143), "PRIVATE")
            p.insert_text((80, 224), "KEEP")
            path = Path(tmp) / "table.pdf"
            job = self.save(src, "preserve", path)
            self.assertFalse(job.raster_digests or job.report())
            with fitz.open(path) as saved:
                self.assertIn("KEEP", saved[0].get_text())
                self.assertNotIn("PRIVATE", saved[0].get_text())
                self.assertEqual(len([d for d in saved[0].get_cdrawings() if d["type"] == "s"]), 2)

    def test_form_value_loss_not_silent(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.draw_line((10, 144), (240, 144), width=1)
            widget = fitz.Widget()
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            widget.field_name = "example"
            widget.field_value = "Value"
            widget.rect = fitz.Rect(20, 240, 200, 275)
            p.add_widget(widget)
            job = PdfRedaction(doc, masks(p), (0, 0, 0), "preserve")
            with self.assertRaisesRegex(ExportValidationError, "表单值"):
                job.apply_vector(doc)

    def test_transparent_pending_annotation_without_app_masks(self):
        for angle, policy in product(range(0, 360, 90), ("preserve", "sanitize", "raster")):
            with self.subTest(angle=angle, policy=policy), fitz.open() as src:
                p = src.new_page(width=240, height=210)
                p.insert_text((67, 127), "PRIVATE")
                p.set_cropbox((9, 7, 220, 202))
                outer = fitz.Rect(44, 72, 148, 152)
                p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(62, 102, 122, 136),
                               "uri": "https://example.org/private"})
                p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(20, 2, 40, 25),
                               "uri": "https://example.org/keep"})
                annot = p.add_redact_annot(outer, fill=False, cross_out=False)
                # Some writers store additional requested positions outside /Rect.
                src.xref_set_key(annot.xref, "QuadPoints", "[161 105 195 105 161 80 195 80]")
                p.set_rotation(angle)
                job = PdfRedaction(src, {}, (0, 0, 0), policy)
                with fitz.open(stream=src.tobytes(), filetype="pdf") as work:
                    if policy != "raster":
                        job.apply_vector(work)
                    out = prepare_pdf_output(work, policy, redaction=job)
                    try:
                        data = out.tobytes(clean=True, garbage=2)
                    finally:
                        if out is not work:
                            out.close()
                with fitz.open(stream=data, filetype="pdf") as check:
                    page = check[0]
                    job.check_page(page, [])
                    self.assertFalse(list(page.annots()))
                    self.assertEqual([link["uri"] for link in page.get_links()],
                                     ["https://example.org/keep"] if policy == "preserve" else [])
                    for rect in (outer, fitz.Rect(152, 98, 186, 123)):
                        clip = (rect + (2, 2, -2, -2)) * p.rotation_matrix
                        self.assertEqual(max(page.get_pixmap(clip=clip).samples), 0)

    def test_cannot_confirm_away_residual_vector_or_rebuilt_page_damage(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "prior.pdf"
            path.write_bytes(b"old")
            for crossing in (True, False):
                with self.subTest(crossing=crossing), fitz.open() as src:
                    page = src.new_page(width=380, height=290)
                    marks(page)
                    if crossing:
                        page.draw_line((10, 125), (315, 125))
                    data = masks(page)
                    job = PdfRedaction(src, data, (0, 0, 0), "preserve")
                    with fitz.open(stream=src.tobytes(), filetype="pdf") as work:
                        job.apply_vector(work)
                        work[0].draw_circle((115, 145), 35, overlay=False)
                        with self.assertRaises(ExportValidationError):
                            save_verified_pdf(work, path, {}, data, redaction=job,
                                              confirm_text_warnings=lambda _: True)
                    self.assertEqual(path.read_bytes(), b"old")
