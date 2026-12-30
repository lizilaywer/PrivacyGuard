# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Regression tests for inherited scan copies and multiline pending redactions."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.pdf_sanitize import POLICIES
from privacyguard.utils.pdf_vector_guard import incoming_areas
from tests.unit.test_pdf_source_covers import output


def inherited_scan(*, split, alpha, reuse=False):
    with fitz.open() as doc:
        first = doc.new_page(width=200, height=140)
        photo = fitz.Pixmap(fitz.csRGB, first.rect.irect, False)
        photo.clear_with(255)
        photo.set_rect((24, 25, 76, 40), (40, 17, 199))
        matte = fitz.Pixmap(fitz.csGRAY, photo.irect, False)
        matte.clear_with(255)
        matte.set_rect((24, 25, 76, 40), (97,))
        first.insert_image(first.rect, stream=photo.tobytes(), mask=matte.tobytes() if alpha else None)
        first.insert_text((16, 110), "KEEP")
        parent = int(doc.xref_get_key(first.xref, "Parent")[1].split()[0])
        resources = doc.xref_get_key(first.xref, "Resources")[1]
        pic = first.get_images()[0][7]
        second = doc.new_page(width=200, height=140)
        ref = doc.get_new_xref()
        doc.update_object(ref, "<<>>")
        paint = f"q 200 0 0 140 0 0 cm /{pic} Do Q " if reuse else ""
        doc.update_stream(ref, (paint + "BT /helv 14 Tf 40 50 Td (SIBLING) Tj ET").encode())
        second.set_contents(ref)
        pages = [p.xref for p in doc]
        for leaf in pages:
            doc.xref_set_key(leaf, "Resources", "null")
        if split:
            # Different branches can reference the same resource dictionary.
            kids = []
            for leaf in pages:
                branch = doc.get_new_xref()
                doc.update_object(branch, f"<< /Type /Pages /Parent {parent} 0 R /Count 1 "
                                          f"/Kids [{leaf} 0 R] /Resources {resources} >>")
                doc.xref_set_key(leaf, "Parent", f"{branch} 0 R")
                kids.append(f"{branch} 0 R")
            doc.xref_set_key(parent, "Kids", "[" + " ".join(kids) + "]")
        else:
            doc.xref_set_key(parent, "Resources", resources)
        return fitz.open(stream=doc.tobytes(), filetype="pdf")


def images(doc):
    return {fitz.Pixmap(doc, i).digest for i in range(1, doc.xref_length())
            if doc.xref_get_key(i, "Subtype")[1] == "/Image"}


QUADS = "[115 126 190 126 115 97 190 97 10 83 92 83 10 59 92 59]"


class InheritedScanTests(unittest.TestCase):
    def test_parent_and_other_branches_do_not_keep_an_unused_unredacted_copy(self):
        with TemporaryDirectory() as tmp:
            for n, (split, alpha, mode) in enumerate(product((False, True), (False, True), POLICIES)):
                with self.subTest(split=split, alpha=alpha, mode=mode), inherited_scan(split=split, alpha=alpha) as src:
                    before = images(src)
                    self.assertEqual(len(before), 2 if alpha else 1)
                    # Compare with alpha to avoid a different white-page blend
                    # once the unused transparency mask has been removed.
                    original = src[1].get_pixmap(alpha=True).digest
                    self.assertFalse(src[1].get_image_info())
                    path = Path(tmp) / f"scan-{n}.pdf"
                    job = output(src, path, mode, {0: {"manual": [QRectF(10, 12, 80, 40)]}})
                    with fitz.open(path) as out:
                        self.assertFalse(before & images(out))
                        self.assertEqual(out[0].get_pixmap().pixel(40, 30), (0, 0, 0))
                        if mode != "raster":
                            self.assertFalse(job.raster_digests)
                            self.assertEqual(out[1].get_pixmap(alpha=True).digest, original)
                            self.assertEqual(out[1].get_text("words"), src[1].get_text("words"))
                            self.assertIn("SIBLING", out[1].get_text())
                            self.assertIn("KEEP", out[0].get_text())
                    self.assertEqual(images(src), before)

    def test_sibling_still_painting_an_image_keeps_its_visible_content(self):
        with TemporaryDirectory() as tmp, inherited_scan(split=True, alpha=False, reuse=True) as src:
            path = Path(tmp) / "visible.pdf"
            output(src, path, "preserve", {0: {"manual": [QRectF(10, 12, 80, 40)]}})
            with fitz.open(path) as out:
                self.assertEqual(out[0].get_pixmap().pixel(40, 30), (0, 0, 0))
                self.assertEqual(out[1].get_pixmap().pixel(40, 30), (40, 17, 199))
                self.assertEqual(out[1].get_pixmap().digest, src[1].get_pixmap().digest)


class PendingRedactionTests(unittest.TestCase):
    def test_multiline_quads_hide_both_runs_without_covering_the_other_ends(self):
        scale = fitz.Matrix(2.5, 2.5)
        with TemporaryDirectory() as tmp:
            for angle, mode in product(range(0, 360, 90), POLICIES):
                with self.subTest(angle=angle, mode=mode), fitz.open() as src:
                    p = src.new_page(width=200, height=140)
                    p.insert_text((18, 35), "KEEP A")
                    p.insert_text((120, 35), "SECRET A")
                    p.insert_text((18, 75), "SECRET B")
                    p.insert_text((120, 75), "KEEP B")
                    for x, name in ((18, "keep"), (120, "hidden")):
                        p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(x, 20, x + 40, 39),
                                       "uri": "https://example.org/" + name})
                    a = p.add_redact_annot((10, 14, 190, 81), fill=False)
                    src.xref_set_key(a.xref, "QuadPoints", QUADS)
                    p.set_cropbox((4, 5, 199, 139))
                    p.set_rotation(angle)
                    expected = p.get_pixmap(matrix=scale, annots=False)
                    for box in (fitz.Rect(111, 9, 186, 38), fitz.Rect(6, 52, 88, 76)):
                        self.assertTrue(expected.set_rect((box * p.rotation_matrix * scale).irect, (0, 0, 0)))
                    path = Path(tmp) / f"{angle}-{mode}.pdf"
                    output(src, path, mode, {})
                    with fitz.open(path) as out:
                        result = out[0]
                        self.assertEqual(fitz.Pixmap(out, result.get_images()[0][0]).digest, expected.digest)
                        self.assertFalse(result.get_text() or list(result.annots()))
                        self.assertEqual([l["uri"] for l in result.get_links()],
                                         ["https://example.org/keep"] if mode == "preserve" else [])

    def test_uncertain_parts_and_solid_preview_keep_the_outer_box(self):
        for kind in ("slant", "mismatch", "solid", "wide"):
            with self.subTest(kind=kind), fitz.open() as src:
                p = src.new_page(width=200, height=140)
                a = p.add_redact_annot((10, 14, 190, 81), fill=False)
                points = QUADS
                if kind == "slant":
                    points = points.replace("115 97", "124 97")
                elif kind == "mismatch":
                    points = points.replace("190", "180")
                else:
                    ap = int(src.xref_get_key(a.xref, "AP/N")[1].split()[0])
                    src.update_stream(ap, b"0 g 11 60 178 65 re f" if kind == "solid" else b"20 w 10 90 m 190 90 l S")
                src.xref_set_key(a.xref, "QuadPoints", points)
                self.assertEqual(list(incoming_areas(p)), [a.rect])
