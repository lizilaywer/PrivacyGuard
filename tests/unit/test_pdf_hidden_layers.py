# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A visible mask must not leave a form value or alternate representation behind."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz
from PyQt6.QtCore import QRectF

from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.pdf_redaction import PdfRedaction
from tests.unit.test_pdf_source_covers import output


def mark(page):
    box = fitz.Rect(45, 10, 195, 60) * page.rotation_matrix
    return {0: {"manual": [QRectF(box.x0, box.y0, box.width, box.height)]}}


def tagged(doc, *, nested=False, key=b"ActualText"):
    p = doc.new_page(width=260, height=160)
    if nested:
        with fitz.open() as src:
            tagged(src, key=key)
            p.show_pdf_page(p.rect, src, 0)
    else:
        p.insert_text((54, 41), "SYNTHETIC")
        ref = p.get_contents()[-1]
        doc.update_stream(ref, b"/Span << /" + key + b" (PRIVATE-ALTERNATE) >> BDC\n"
                          + doc.xref_stream(ref) + b"\nEMC")
        p.insert_text((25, 113), "Keep")
    return p


def add_field(p, rect=(50, 18, 181, 55)):
    w = fitz.Widget()
    w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    w.field_name, w.field_value = "SAMPLE", "PRIVATE-FIELD"
    w.rect = fitz.Rect(rect)
    p.add_widget(w)


class HiddenLayers(unittest.TestCase):
    def test_graphic_after_text_does_not_paint_over_replacement(self):
        from privacyguard.utils.pdf_sanitize import render_for_raster

        for rotation in range(0, 360, 90):
            for shade in (0, 1):
                with self.subTest(rotation=rotation, shade=shade), fitz.open() as src:
                    p = src.new_page(width=220, height=150)
                    p.insert_text((37, 61), "SECRET")
                    p.set_rotation(rotation)
                    word = fitz.Rect(24, 30, 166, 74) * p.rotation_matrix
                    graphic = fitz.Rect(19, 20, 174, 87) * p.rotation_matrix
                    digests = []
                    for overlap in (False, True):
                        text = {"rect": QRectF(word.x0, word.y0, word.width, word.height),
                                "replace_text": "ALIAS", "reading_turn": rotation}
                        seal = {"rect": QRectF(graphic.x0, graphic.y0, graphic.width, graphic.height),
                                "rule": "印章"}
                        masks = {0: {"ocr": [text], "manual": [seal] if overlap else []}}
                        job = PdfRedaction(src, masks, (shade,)*3, "raster")
                        pix, scale = render_for_raster(p, 144)
                        job.paint_raster(p, pix, scale)
                        patch = fitz.Pixmap(fitz.csRGB, (word * fitz.Matrix(scale, scale)).irect, False)
                        patch.copy(pix, patch.irect)
                        self.assertFalse(patch.is_unicolor)
                        digests.append(patch.digest)
                    self.assertEqual(digests[0], digests[1])

    def test_inline_and_nested_alternative_removed(self):
        for nested in (False, True):
            for key in (b"ActualText", b"Ac#74ualText", b"Alt"):
                for policy in ("preserve", "sanitize", "raster"):
                    with self.subTest(nested=nested, key=key, policy=policy), TemporaryDirectory() as tmp, fitz.open() as src:
                        p = tagged(src, nested=nested, key=key)
                        p.set_rotation(270 if nested else 0)
                        path = Path(tmp) / "saved.pdf"
                        output(src, path, policy, mark(p))
                        with fitz.open(path) as saved:
                            for ref in range(1, saved.xref_length()):
                                if saved.xref_is_stream(ref):
                                    self.assertNotIn(b"PRIVATE-ALTERNATE", saved.xref_stream(ref))
                            self.assertNotIn("PRIVATE", saved[0].get_text())
                            clip = fitz.Rect(55, 21, 156, 48) * p.rotation_matrix
                            self.assertEqual(max(saved[0].get_pixmap(clip=clip).samples), 0)
                            keep = fitz.Rect(22, 92, 90, 122) * p.rotation_matrix
                            self.assertLess(min(saved[0].get_pixmap(clip=keep).samples), 64)

    def test_field_under_mask_cannot_reappear(self):
        for angle in range(0, 360, 90):
            with self.subTest(angle=angle), TemporaryDirectory() as tmp, fitz.open() as src:
                p = src.new_page(width=260, height=160)
                add_field(p)
                p.set_rotation(angle)
                path = Path(tmp) / "saved.pdf"
                with self.assertRaisesRegex(ExportValidationError, "表单"):
                    output(src, path, "preserve", mark(p))
                self.assertFalse(path.exists())
                output(src, path, "raster", mark(p))
                with fitz.open(path) as saved:
                    self.assertFalse(list(saved[0].widgets()))
                    self.assertNotIn("PRIVATE", saved[0].get_text())
                    clip = fitz.Rect(55, 21, 156, 48) * p.rotation_matrix
                    self.assertEqual(max(saved[0].get_pixmap(clip=clip).samples), 0)

    def test_field_outside_mask_keeps_its_value(self):
        with TemporaryDirectory() as tmp, fitz.open() as src:
            p = src.new_page(width=260, height=160)
            p.insert_text((56, 42), "SECRET")
            add_field(p, (50, 90, 181, 120))
            path = Path(tmp) / "saved.pdf"
            output(src, path, "preserve", mark(p))
            with fitz.open(path) as saved:
                q = saved[0]
                self.assertEqual(q.first_widget.field_value, "PRIVATE-FIELD")
                self.assertNotIn("SECRET", q.get_text())

    def test_failed_character_removal_triggers_safe_page_rebuild(self):
        with TemporaryDirectory() as tmp, fitz.open() as src:
            p = src.new_page(width=260, height=160)
            p.insert_text((58, 42), "DO-NOT-PUBLISH")
            path = Path(tmp) / "saved.pdf"
            with patch("privacyguard.utils.pdf_redaction.remove_pdf_content", return_value=True):
                job = output(src, path, "preserve", mark(p))
            self.assertIn(0, job.raster_digests)
            with fitz.open(path) as saved:
                self.assertNotIn("DO-NOT-PUBLISH", saved[0].get_text())

    def test_field_and_external_structure_are_detected_before_layout_export(self):
        from privacyguard.utils.pdf_exposure import raster_reason
        from privacyguard.utils.pdf_inventory import inventory_pdf
        with fitz.open() as src:
            p = src.new_page(width=260, height=160)
            add_field(p)
            self.assertIn("表单", raster_reason(src, mark(p), inventory_pdf(src)))
        with fitz.open() as src:
            p = src.new_page(width=260, height=160)
            p.insert_text((58, 42), "TAGGED")
            src.xref_set_key(src.pdf_catalog(), "StructTreeRoot",
                             "<< /Type /StructTreeRoot /K [<< /Type /StructElem /Alt (PRIVATE) >>] >>")
            self.assertIn("替代", raster_reason(src, mark(p), inventory_pdf(src)))
            with self.assertRaisesRegex(ExportValidationError, "替代"):
                PdfRedaction(src, mark(p), (0, 0, 0), "preserve").apply_vector(src)
