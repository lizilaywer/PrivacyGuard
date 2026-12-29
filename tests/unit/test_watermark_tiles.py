# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic PDF regression cases for visible, cropped and off-sheet watermarks."""
import unittest
from unittest.mock import patch

import fitz

from privacyguard.utils import watermark as wm, watermark_edit as edit
from tests.unit.test_watermark import put

LABEL = "示例" + "0" * 17
OPERAND = LABEL.encode("utf-16-be").hex().encode()


def tiles(page, *, columns=False, displaced=False, missing=False, label=LABEL, split=False):
    doc = page.parent
    page.insert_font(fontname="china-ss")
    resource = int(doc.xref_get_key(page.xref, "Resources")[1].split()[0])
    doc.xref_set_key(resource, "ExtGState/Test", "<< /ca .15 /CA .15 >>")
    data = bytearray(page.read_contents() + b"\nq /Test gs .25 .25 .25 rg\n")
    xs = [-480, 120, 720, 1320, 1920]
    if displaced:
        xs[0] -= 25
    ys = range(-480, 2521, 600)
    points = [(x, y) for y in ys for x in xs]
    if columns:
        points.sort()
    show = b"<%s> Tj" % label.encode("utf-16-be").hex().encode()
    if split:
        show = b" ".join(b"<%s> Tj" % part.encode("utf-16-be").hex().encode()
                         for part in (label[:2], label[2:-1], label[-1:]))
    for x, y in points[int(missing):]:
        data.extend(b"q .70711 -.70711 .70711 .70711 %d %d cm BT /china-ss 30 Tf %s ET Q\n"
                    % (x, y, show))
    ref = doc.get_new_xref()
    doc.update_object(ref, "<<>>")
    doc.update_stream(ref, bytes(data) + b"Q\n")
    page.set_contents(ref)
    return ref


def fixture(doc, *, columns=False, rotation=0, **kw):
    with fitz.open() as src:
        s = src.new_page(width=1900, height=2670)
        s.insert_text((130, 150), "Visible source")
        s.insert_text((145, 280), "Hidden OCR text", render_mode=3)
        s.insert_text((130, 420), "原文证号 " + "0" * 17, fontname="china-t")
        s.draw_circle((640, 1380), 100, color=(1, 0, 0))
        p = doc.new_page(width=1900, height=2670)
        p.show_pdf_page(p.rect, src, 0)
    p.set_rotation(rotation)
    before = edit.fingerprint(p)
    tiles(p, columns=columns, **kw)
    return p, before


class TileTests(unittest.TestCase):
    def test_both_orders_all_rotations_no_old_stream_or_extra_extractions(self):
        for rotation in range(0, 360, 90):
            for columns in (False, True):
                with self.subTest(rotation=rotation, columns=columns), fitz.open() as d:
                    p, before = fixture(d, columns=columns, rotation=rotation)
                    quick = wm.inspect_page(p, quick=True)
                    self.assertEqual(quick.count, 15)
                    self.assertFalse(quick.text_proof)
                    with self.assertRaises(ValueError):
                        edit.remove_page_marks(d, p, quick)
                    approval = wm.inspect_page(p)
                    self.assertNotIn(LABEL, repr(approval))
                    self.assertEqual(approval.count, 15)
                    forms = p.get_xobjects()
                    old = set(p.get_contents())
                    retired = set()
                    with (patch.object(edit, "_fork_forms", side_effect=AssertionError),
                          patch.object(edit, "_isolate", side_effect=AssertionError),
                          patch.object(edit, "page_lines", wraps=wm.page_lines) as read):
                        self.assertEqual(edit.remove_page_marks(d, p, approval, retired=retired), 15)
                        self.assertEqual(read.call_count, 2)
                    self.assertEqual(retired, old)
                    self.assertEqual(forms, p.get_xobjects())
                    with fitz.open(stream=d.tobytes(garbage=1)) as reopened:
                        self.assertEqual(before, edit.fingerprint(reopened[0]))
                        self.assertFalse(any(reopened.xref_is_stream(x) for x in retired))
                        self.assertFalse(any(OPERAND in reopened.xref_stream(x).lower()
                                             for x in range(1, reopened.xref_length()) if reopened.xref_is_stream(x)))

    def test_changed_off_sheet_column_invalidates_visible_approval(self):
        with fitz.open() as d:
            page, _ = fixture(d)
            approved = wm.inspect_page(page)
            tiles_only = page.get_contents()[0]
            d.update_stream(tiles_only, page.read_contents().replace(b"-480 ", b"-505 "))
            changed = wm.inspect_page(page)
            self.assertEqual(approved.count, changed.count)
            self.assertFalse(changed.uncertain)
            with self.assertRaises(ValueError):
                edit.remove_page_marks(d, page, approved)
            self.assertEqual(edit.remove_page_marks(d, page, changed), 15)

    def test_merged_document_shared_grid_keeps_other_page_until_approved(self):
        with fitz.open() as d, fitz.open() as src:
            s, before = fixture(src)
            for _ in range(2):
                p = d.new_page(width=s.rect.width, height=s.rect.height)
                p.show_pdf_page(p.rect, src, 0)
            retired = set()
            for i in range(2):
                self.assertEqual(wm.inspect_page(d[i]).count, 15)
                self.assertEqual(edit.remove_page_marks(d, d[i], wm.inspect_page(d[i]), retired=retired), 15)
                self.assertEqual(edit.fingerprint(d[i]), before)
            with fitz.open(stream=d.tobytes(garbage=1)) as out:
                self.assertTrue(retired)
                self.assertFalse(any(out.xref_is_stream(ref) for ref in retired))
                self.assertEqual([edit.fingerprint(p) for p in out], [before, before])

    def test_missing_corner_or_unrelated_style_cannot_permit_partial_deletion(self):
        for missing in (True, False):
            with self.subTest(missing=missing), fitz.open() as d:
                p, _ = fixture(d, missing=missing)
                if not missing:
                    put(p, LABEL, x=2300, y=800, size=28, alpha=.17)
                before = p.read_contents()
                marks = wm.inspect_page(p)
                self.assertTrue(marks.uncertain)
                self.assertEqual(edit.remove_page_marks(d, p, marks), 0)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), 0)
                self.assertEqual(p.read_contents(), before)

    def test_invisible_or_isolated_duplicate_stops_bisection(self):
        for y, mode in ((-250, 0), (390, 3)):
            with self.subTest(y=y), fitz.open() as d:
                p = d.new_page()
                put(p, LABEL, x=80, y=580, size=22, alpha=.15)
                put(p, LABEL, x=80, y=y, size=22, alpha=.15, render_mode=mode)
                marks = wm.inspect_page(p)
                self.assertEqual(marks.count, 1)
                self.assertTrue(marks.uncertain)
                self.assertEqual(edit.remove_page_marks(d, p, marks), 0)

    def test_reachable_unused_form_alias_is_never_removed_from_shared_resources(self):
        with fitz.open() as d, fitz.open() as src:
            s = src.new_page()
            put(s, LABEL, x=80, y=580, size=22, alpha=.15)
            p = d.new_page()
            inner = p.show_pdf_page(p.rect, src, 0)
            resource = int(d.xref_get_key(p.xref, "Resources")[1].split()[0])
            d.xref_set_key(resource, "XObject/Other", f"{inner} 0 R")
            original = p.read_contents(), d.xref_stream(inner), p.get_xobjects()
            marks = wm.inspect_page(p)
            self.assertTrue(marks.count)
            self.assertEqual(edit.remove_page_marks(d, p, marks), 0)
            self.assertEqual((p.read_contents(), d.xref_stream(inner), p.get_xobjects()), original)

    def test_hidden_and_unused_forms_block_both_edit_paths(self):
        for bulk in (False, True):
            for hidden in (False, True):
                with self.subTest(bulk=bulk, hidden=hidden), fitz.open() as d, fitz.open() as src:
                    s = src.new_page(width=1900, height=2670)
                    put(s, LABEL, y=380, size=30, alpha=.15)
                    p = d.new_page(width=1900, height=2670)
                    p.show_pdf_page(p.rect, src, 0, oc=d.add_ocg("Optional", on=False) if hidden else 0)
                    if not hidden:
                        d.update_stream(p.get_contents()[0], b"q Q")
                    if bulk:
                        tiles(p)
                    else:
                        p.insert_text((80, 580), LABEL, fontname="china-ss", fontsize=22, fill_opacity=.15,
                                      morph=(fitz.Point(80, 580), fitz.Matrix(45)))
                    with fitz.open(stream=d.tobytes(garbage=1)) as work:
                        q = work[0]
                        initial = q.read_contents()
                        marks = wm.inspect_page(q)
                        self.assertEqual(marks.count, 15 if bulk else 1)
                        self.assertEqual(edit.remove_page_marks(work, q, marks), 0)
                        self.assertEqual(initial, q.read_contents())

    def test_corner_contact_does_not_hide_a_second_copy_or_partial_name(self):
        for copy in (LABEL, "示例", "0" * 17):
            with self.subTest(length=len(copy)), fitz.open() as d:
                p = d.new_page()
                put(p, LABEL, x=120, y=600, size=30, alpha=.15)
                put(p, copy, x=-100 if copy == LABEL else -500, y=80, size=14, alpha=.15)
                original = p.read_contents()
                self.assertTrue(wm.inspect_page(p).uncertain)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), 0)
                self.assertEqual(original, p.read_contents())

    def test_single_opaque_small_field_cannot_authorize_a_cut(self):
        with fitz.open() as d:
            for name in ("保单", "营业执照", "判决书", "项目甲", "信用卡", "原告"):
                p = d.new_page()
                put(p, name + "0" * 17, x=80, y=600, size=16, tone=0)
                self.assertFalse(wm.inspect_page(p, quick=True).count)
                self.assertFalse(wm.inspect_page(p, manual=True).count)

    def test_unmatched_credential_fragments_never_authorize_a_partial_cut(self):
        for fragment in ("示例", "0" * 12, "0" * 6, "证号" + "0" * 17):
            with self.subTest(fragment=fragment), fitz.open() as d:
                p = d.new_page()
                put(p, "律师执业证号" + "0" * 17 + "示例律师", size=19, alpha=.2)
                put(p, fragment, x=-500, y=-250, size=19, alpha=.2)
                original = p.read_contents()
                self.assertEqual(wm.inspect_page(p, quick=True).count, 1)
                self.assertTrue(wm.inspect_page(p).uncertain)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), 0)
                self.assertEqual(p.read_contents(), original)

    def test_full_off_sheet_credentials_warn_on_pages_without_visible_anchor(self):
        for angle in (0, 45, 90, 180):
            with self.subTest(angle=angle), fitz.open() as d:
                p = d.new_page()
                put(p, LABEL, x=1500, y=300, angle=angle)
                self.assertEqual(wm.inspect_page(p, quick=True).count, 0)
                self.assertTrue(wm.inspect_page(p).uncertain)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), 0)
        with fitz.open() as d:
            p = d.new_page()
            put(p, LABEL, render_mode=3, alpha=.2)
            self.assertTrue(wm.inspect_page(p).uncertain)

    def test_dark_tilted_record_fields_and_conflicting_same_text_are_protected(self):
        with fitz.open() as d:
            p = d.new_page()
            put(p, "档案" + "0" * 17, tone=0, size=20)
            self.assertFalse(wm.inspect_page(p, quick=True).count)
            p = d.new_page()
            put(p, LABEL, alpha=.2, size=20)
            put(p, LABEL, x=16, y=278, size=21, tone=0, angle=25)
            before = p.read_contents()
            self.assertTrue(wm.inspect_page(p).uncertain)
            self.assertEqual(wm.remove_watermark_from_stream(d, p), 0)
            self.assertEqual(p.read_contents(), before)

    def test_named_property_operators_or_failed_trial_do_not_mutate_original(self):
        with fitz.open() as d:
            p, _ = fixture(d)
            ref = p.get_contents()[0]
            original = p.read_contents()
            for data in (b"/Span /Named BDC\n" + original + b"EMC", original.replace(OPERAND, OPERAND.upper(), 1)):
                d.update_stream(ref, data)
                marks = wm.inspect_page(p)
                self.assertEqual(marks.count, 15)
                self.assertEqual(edit.remove_page_marks(d, p, marks), 0)
                self.assertEqual(p.read_contents(), data)
            d.update_stream(ref, original)
            with patch.object(edit, "_graphics", side_effect=[(), ("modified",)]):
                self.assertEqual(edit.remove_page_marks(d, p, wm.inspect_page(p)), 0)
            self.assertEqual(p.read_contents(), original)

    def test_different_label_and_same_number_in_body_are_preserved_correctly(self):
        with fitz.open() as d:
            p, before = fixture(d)
            put(p, "DRAFT", size=78, x=750, y=1300)
            retired = set()
            self.assertEqual(edit.remove_page_marks(d, p, wm.inspect_page(p), retired=retired), 16)
            self.assertEqual(edit.fingerprint(p), before)
            self.assertEqual(len(retired), 1)

    def test_independent_numbers_fields_and_identical_horizontal_body_are_not_marks(self):
        with fitz.open() as d:
            p = d.new_page()
            for i, field in enumerate(("借据", "发票", "订单", "合计")):
                put(p, "0"*17 + field, x=35+i*72, y=400, tone=0, size=16)
            put(p, "000000", x=8, y=175, size=22, alpha=.15)
            put(p, LABEL, x=56, y=720, angle=0, size=22, alpha=.15)
            before = edit.fingerprint(p)
            put(p, LABEL, x=80, y=580, size=22, alpha=.15)
            marks = wm.inspect_page(p)
            self.assertEqual(marks.count, 1)
            self.assertEqual(edit.remove_page_marks(d, p, marks), 1)
            self.assertEqual(edit.fingerprint(p), before)
