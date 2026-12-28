# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp40 watermarks. All names, numbers and document content are synthetic."""
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import fitz

from privacyguard.utils.watermark import (
    detect_watermark_spans, inspect_page, remove_watermark_from_stream, sample_pages,
)
from privacyguard.utils.watermark_edit import fingerprint, remove_page_marks
from privacyguard.utils.watermark_stream import (
    UnsupportedStream, parse_bt_et_segments, parse_qq_blocks, text_sites,
)


def put(p, text="DRAFT", *, x=92, y=392, angle=45, size=32, tone=.65, alpha=1, **kw):
    p.insert_text((x, y), text, fontsize=size, color=(tone,)*3, fill_opacity=alpha,
                  fontname="china-s" if not text.isascii() else "helv",
                  morph=(fitz.Point(x, y), fitz.Matrix(angle)), **kw)


def explicit(p, *, locked=False):
    obj = p.add_freetext_annot((52, 125, 290, 165), "EXPLICIT SAMPLE", fontsize=21)
    ref = obj.xref
    p.parent.xref_set_key(ref, "Subtype", "/Watermark")
    if locked:
        p.parent.xref_set_key(ref, "F", "132")
    return ref


class WatermarkTests(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open()
        self.addCleanup(self.doc.close)
        self.p = self.doc.new_page()

    def test_qt_watermark_workflow_in_isolated_process(self):
        env = os.environ.copy()
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        if env["QT_QPA_PLATFORM"] == "offscreen":
            env.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "tests.integration.test_watermark_gui"],
            env=env, capture_output=True, text=True, errors="replace", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_sampling_is_constant_and_covers_a_cover_and_appendix(self):
        for total in (0, 1, 2, 3, 4, 5, 6, 7, 11, 1000, 50000):
            pages = sample_pages(total)
            self.assertLessEqual(len(pages), 6)
            self.assertEqual(len(set(pages)), len(pages))
            self.assertTrue(all(0 <= p < total for p in pages))
            if total > 2:
                self.assertEqual(pages[:2], (0, 1))
                self.assertIn(total-1, pages)

    def test_image_only_or_over_budget_never_enters_text_extraction(self):
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 16, 16), False)
        pix.clear_with(227)
        self.p.insert_image(self.p.rect, pixmap=pix)
        with patch("privacyguard.utils.watermark.page_lines", side_effect=AssertionError):
            self.assertFalse(inspect_page(self.p, quick=True).count)
            put(self.p)
            with patch("privacyguard.utils.watermark._MAX_STREAM_BYTES", 1):
                self.assertFalse(inspect_page(self.p, quick=True).count)
        self.assertEqual(inspect_page(self.p).count, 1)

    def test_bounded_expansion_of_flate_text_in_pages_and_nested_forms(self):
        p = self.p
        put(p, "A" * 100, angle=0)
        ref = p.get_contents()[0]
        self.doc.update_stream(ref, self.doc.xref_stream(ref) * 2000)
        self.assertLess(len(self.doc.xref_stream_raw(ref)), 8192)
        with fitz.open() as other, patch("privacyguard.utils.watermark.page_lines", side_effect=AssertionError):
            target = other.new_page()
            target.show_pdf_page(target.rect, self.doc, 0)
            self.assertFalse(inspect_page(p, quick=True).count)
            self.assertFalse(inspect_page(target, quick=True).count)

    def test_probe_limits_repeated_placements_not_just_unique_form_bytes(self):
        with fitz.open() as source:
            other = source.new_page()
            other.insert_text((50, 80), ("Ordinary numerical column 0000000000\n" * 24), fontsize=10)
            put(other, size=46)
            self.p.show_pdf_page(self.p.rect, source, 0)
        self.assertEqual(inspect_page(self.p, quick=True).count, 1)
        ref = self.p.get_contents()[0]
        content = self.doc.xref_stream(ref)
        with patch("privacyguard.utils.watermark.page_lines", side_effect=AssertionError):
            for compress in (0, 1):
                self.doc.update_stream(ref, content * 120, compress=compress)
                self.assertFalse(inspect_page(self.p, quick=True).count)
        self.doc.update_stream(ref, content)
        self.assertEqual(inspect_page(self.p, quick=True).count, 1)

    def test_dense_text_or_many_annotations_leave_the_expensive_check_to_manual(self):
        p = self.p
        self.p.insert_text((20, 60), "Init")
        self.doc.update_stream(p.get_contents()[0],
                               b"BT /helv 16 Tf 40 805 Td " + b"(ordinary table row) Tj 0 -14 Td " * 950 + b" ET")
        put(p, size=60)
        with patch("privacyguard.utils.watermark.page_lines", side_effect=AssertionError):
            self.assertFalse(inspect_page(p, quick=True).count)
        self.assertEqual(inspect_page(p).count, 1)
        page = self.doc.new_page()
        for i in range(35):
            page.add_text_annot((60, 60 + i * 12), "note")
        ref = explicit(page)
        with patch.object(fitz.Page, "load_annot", side_effect=AssertionError):
            self.assertFalse(inspect_page(page, quick=True).count)
        self.assertEqual(inspect_page(page).annotation_refs, (ref,))

    def test_gray_fields_and_abbreviations_survive_alongside_a_real_watermark(self):
        for text, angle, size in (
                ("银行账号00000000000000000", 15, 14), ("00000000000000000号合同", 45, 24),
                ("统一信用代码000000000000000", 34, 21), ("00000000000000000案号", 40, 24),
                ("COPY", 28, 14), ("CONFIDENTIAL", 15, 16), ("机密", 45, 17),
                ("草稿", 15, 14), ("仅供申请人使用", 35, 26), ("WM", 42, 25),
                ("内部资料", 0, 42)):
            with self.subTest(text=text, angle=angle):
                p = self.doc.new_page()
                put(p, text, x=160, y=391, size=size, angle=angle, tone=.62)
                self.assertFalse(inspect_page(p, quick=True).count)
                self.assertFalse(inspect_page(p, manual=True).count)
                control = p.get_pixmap().samples
                put(p, "DRAFT", x=220, y=650, size=60)
                self.assertEqual(inspect_page(p, quick=True).count, 1)
                self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
                self.assertEqual(p.get_pixmap().samples, control)

    def test_repetition_in_a_table_and_matching_chart_style_are_not_consent(self):
        p = self.p
        for i in range(3):
            put(p, "签字日期", x=60 + i*139, y=155 + i*209, size=16, angle=25)
            put(p, "工作单位", x=60 + i*139, y=215 + i*209, size=18, angle=25)
        put(p, "COPY", x=192, y=384, size=32, angle=42)
        put(p, "ORIGINAL", x=260, y=448, size=32, angle=42)
        self.assertFalse(inspect_page(p, quick=True).count)
        control = p.get_pixmap().samples
        put(p, "DRAFT", x=202, y=601, size=64, angle=42)
        marks = inspect_page(p)
        self.assertEqual(marks.text_count, 1)
        self.assertEqual(remove_page_marks(self.doc, p, marks), 1)
        self.assertEqual(p.get_pixmap().samples, control)

    def test_deep_but_small_stream_list_with_doubled_credentials(self):
        p = self.p
        for row in range(46):
            p.insert_text((70, 80 + 12 * row), f"Ordinary body {row}", fontsize=10)
        for y in (86, 196, 306, 416, 526, 636, 746):
            for x in (-55, 84, 220, 382):
                for _ in range(2):
                    put(p, "00000000000000000 示例", size=26, x=x, y=y, tone=.25, angle=-45)
        self.assertEqual(inspect_page(p, quick=True).count, 28)
        marks = inspect_page(p)
        self.assertEqual(remove_page_marks(self.doc, p, marks), 28)
        self.assertEqual(p.get_text().count("Ordinary body"), 46)
        self.assertNotIn("000000", p.get_text())
        self.assertNotIn("示例", p.get_text())

    def test_faded_horizontal_label_after_many_body_lines_in_all_display_rotations(self):
        p = self.p
        for i in range(60):
            p.insert_text((70, 66 + 12 * i), f"Body {i}", fontsize=10)
        put(p, "内部资料", x=152, y=420, angle=0, size=64, alpha=.21, tone=.4)
        for angle in (0, 90, 180, 270):
            p.set_rotation(angle)
            with fitz.open(stream=self.doc.tobytes()) as copy:
                target = copy[0]
                self.assertEqual(inspect_page(target, quick=True).count, 1)
                self.assertFalse(copy.is_dirty)
                self.assertEqual(remove_watermark_from_stream(copy, target), 1)
                self.assertFalse(inspect_page(target).count)
                self.assertEqual(target.get_text().count("Body"), 60)
                self.assertEqual(target.rotation, angle)

    def test_colored_dates_tables_mild_skew_hidden_and_ordinary_tilted_labels(self):
        p = self.p
        put(p, "2026年度公开目录", angle=0, size=16, y=80)
        put(p, "2026年预算列", angle=90, size=19, x=38)
        put(p, "2026年预算", angle=42, size=25)
        put(p, "DRAFT", size=15, angle=0, y=675)
        put(p, "CONFIDENTIAL", size=40, angle=3, y=90, tone=0)
        put(p, "内部资料", size=24, angle=45, y=640, render_mode=3)
        p.add_stamp_annot(fitz.Rect(110, 440, 245, 480))
        original = p.read_contents()
        self.assertEqual(inspect_page(p, quick=True).count, 0)
        self.assertFalse(remove_watermark_from_stream(self.doc, p))
        self.assertEqual(original, p.read_contents())

    def test_opaque_captions_and_colored_seal_survive_removal_of_a_real_mark(self):
        p = self.p
        put(p, "样本", angle=35, x=15, y=85, size=24, tone=.08)
        put(p, "COPY", angle=20, x=40, y=440, size=29, tone=0)
        p.insert_text((235, 355), "机密", fontsize=32, fontname="china-s", color=(.82, .03, .02),
                      morph=(fitz.Point(235, 355), fitz.Matrix(-22)))
        p.draw_oval((210, 300, 340, 430), color=(.82, .03, .02), width=4)
        self.assertFalse(inspect_page(p, quick=True).count)
        self.assertFalse(inspect_page(p, manual=True).count)
        control = p.get_pixmap().samples
        put(p, "DRAFT", x=106, y=461, tone=0, size=65)
        self.assertNotEqual(p.get_pixmap().samples, control)
        self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
        self.assertEqual(p.get_pixmap().samples, control)

    def test_translucent_seal_and_pale_cover_title_are_preserved_at_all_rotations(self):
        p = self.p
        put(p, "内部资料", x=206, y=367, size=48, angle=0, tone=.83)
        p.insert_text((245, 485), "机密", fontsize=35, fontname="china-s", color=(.85, .02, .02),
                      fill_opacity=.38, morph=(fitz.Point(245, 485), fitz.Matrix(29)))
        p.draw_oval((220, 394, 360, 534), color=(.85, .02, .02), width=4)
        for angle in (0, 90, 180, 270):
            p.set_rotation(angle)
            with self.subTest(angle=angle), fitz.open(stream=self.doc.tobytes()) as doc:
                page = doc[0]
                self.assertFalse(inspect_page(page, quick=True).count)
                self.assertFalse(inspect_page(page, manual=True).count)
                control = page.get_pixmap().samples
                put(page, size=54, x=215, y=555, alpha=.4)
                self.assertEqual(remove_watermark_from_stream(doc, page), 1)
                self.assertEqual(page.get_pixmap().samples, control)

    def test_large_pale_blue_diagonal_notice_is_distinct_from_small_colored_seals(self):
        p = self.p
        for x, color in ((118, (.18, .38, .68)), (307, (.84, .08, .02))):
            p.insert_text((x, 350), "机密", fontsize=45, fontname="china-s", color=color,
                          fill_opacity=.20, morph=(fitz.Point(x, 350), fitz.Matrix(43)))
        self.assertFalse(inspect_page(p, quick=True).count)
        control = p.get_pixmap().samples
        p.insert_text((88, 612), "仅供内部使用", fontsize=95, fontname="china-s",
                      color=(.18, .38, .68), fill_opacity=.20,
                      morph=(fitz.Point(88, 612), fitz.Matrix(43)))
        self.assertEqual(inspect_page(p, quick=True).count, 1)
        self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
        self.assertEqual(p.get_pixmap().samples, control)

    def test_approval_evidence_does_not_accept_swapped_text_or_position(self):
        put(self.p)
        approved = inspect_page(self.p)
        self.assertEqual(approved.text_count, 1)
        self.assertNotIn("DRAFT", repr(approved))
        for kw in (dict(text="SAMPLE"), dict(x=155)):
            other = self.doc.new_page()
            put(other, **kw)
            different = inspect_page(other)
            self.assertEqual(different.count, approved.count)
            self.assertNotEqual(different, approved)
            before = other.read_contents()
            with self.assertRaises(ValueError):
                remove_page_marks(self.doc, other, approved)
            with self.assertRaises(ValueError):
                remove_page_marks(self.doc, other, inspect_page(other, quick=True))
            self.assertEqual(before, other.read_contents())

    def test_positive_does_not_grant_removal_of_other_graphics_or_text(self):
        p = self.p
        put(p, "表头", angle=90, x=60)
        put(p, "Chart label", angle=28, x=210, y=552)
        p.draw_line((140, 185), (155, 425), width=2.0)
        put(p, "Ordinary body", angle=0, x=80, y=339, tone=0)
        put(p, "00000000000000000 示例", size=19, tone=.25)
        original = p.read_contents()
        ref = p.get_contents()[0]
        self.doc.update_stream(ref, b"q\n" + original + b"\nQ")
        p.set_contents(ref)
        self.assertEqual(inspect_page(p, quick=True).text_count, 1)
        self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
        with fitz.open(stream=self.doc.tobytes(garbage=4)) as result:
            view = result[0]
            self.assertEqual(len(view.get_drawings()), 1)
            self.assertNotIn("000000", view.get_text())
            for text in ("表头", "Chart label", "Ordinary body"):
                self.assertIn(text, view.get_text())

    def test_no_writes_on_inspection_and_outside_page_ends_recognized(self):
        p = self.p
        put(p, "00000000000000000示例", x=469, size=21, tone=0)
        for rotation in (0, 90, 180, 270):
            p.set_rotation(rotation)
            with fitz.open(stream=self.doc.tobytes()) as copy:
                target = copy[0]
                self.assertEqual(inspect_page(target, quick=True).text_count, 1)
                self.assertFalse(copy.is_dirty)
                self.assertEqual(remove_watermark_from_stream(copy, target), 1)
                self.assertEqual(target.rotation, rotation)
                self.assertFalse(inspect_page(target).count)

    def test_lawyer_alpha_and_common_labels(self):
        for label, angle in (("草稿", 27), ("CONFIDENTIAL", -39), ("仅供内部使用", 58),
                             ("00000000000000000某某", -31), ("示例00000000000000000", 42),
                             ("内部资料", 0)):
            page = self.doc.new_page()
            put(page, label, x=181, y=420, angle=angle, tone=0, alpha=.3)
            with self.subTest(label=label):
                self.assertEqual(inspect_page(page, quick=True).count, 1)
                self.assertEqual(remove_watermark_from_stream(self.doc, page), 1)

    def test_repeated_faded_background_and_single_chart_label(self):
        p = self.p
        put(p, "示例机构", size=20, x=62, y=155)
        self.assertFalse(inspect_page(p).count)
        put(p, "示例机构", size=20, x=252, y=362)
        put(p, "示例机构", size=20, x=385, y=574)
        self.assertEqual(len(detect_watermark_spans(p)), 3)
        self.assertEqual(remove_watermark_from_stream(self.doc, p), 3)
        self.assertFalse(p.get_text())

    def test_shared_page_contents_only_target_changes(self):
        put(self.p, "DRAFT")
        self.doc.fullcopy_page(0)
        target, other = self.doc[0], self.doc[1]
        other.set_contents(target.get_contents()[0])
        before = other.read_contents()
        self.assertTrue(remove_watermark_from_stream(self.doc, target))
        self.assertNotIn("DRAFT", target.get_text())
        self.assertEqual(other.read_contents(), before)
        self.assertIn("DRAFT", other.get_text())

    def test_shared_nested_form_is_private_and_keeps_unrelated_body(self):
        with fitz.open() as src:
            page = src.new_page()
            put(page, "Body", y=122, angle=0, tone=0)
            put(page)
            for i in range(2):
                p = self.doc[i] if not i else self.doc.new_page()
                p.show_pdf_page(p.rect, src, 0)
        a, b = self.doc[0], self.doc[1]
        self.assertEqual(a.get_xobjects()[-1][0], b.get_xobjects()[-1][0])
        self.assertEqual(remove_watermark_from_stream(self.doc, a), 1)
        with fitz.open(stream=self.doc.tobytes(garbage=4)) as out:
            self.assertIn("Body", out[0].get_text())
            self.assertNotIn("DRAFT", out[0].get_text())
            self.assertIn("DRAFT", out[1].get_text())

    def test_rotated_invocation_of_plain_form(self):
        with fitz.open() as src:
            source = src.new_page()
            put(source, x=152, y=360, angle=0, size=55)
            self.p.show_pdf_page(self.p.rect, src, 0, rotate=40)
        self.assertEqual(inspect_page(self.p).count, 1)
        self.assertTrue(remove_watermark_from_stream(self.doc, self.p))

    def test_watermark_annot_removal_keeps_stamps_locked_and_notes(self):
        p = self.p
        ref = explicit(p)
        locked = explicit(p, locked=True)
        p.add_text_annot((40, 51), "Keep this note")
        p.add_stamp_annot((145, 262, 240, 370))
        marks = inspect_page(p, quick=True)
        self.assertEqual(marks.annotation_refs, (ref,))
        before = [a for a in p.annot_xrefs() if a[0] != ref]
        self.assertIn(locked, [a[0] for a in before])
        self.assertEqual(remove_page_marks(self.doc, p, marks), 1)
        with fitz.open(stream=self.doc.tobytes(garbage=1)) as clean:
            self.assertEqual(clean[0].annot_xrefs(), before)
            self.assertEqual(fingerprint(p), fingerprint(clean[0]))

    def test_invisible_and_off_page_annotations_have_no_prompt_or_edit(self):
        ref = explicit(self.p)
        self.doc.xref_set_key(ref, "CA", "0")
        hidden = explicit(self.p)
        self.doc.xref_set_key(hidden, "F", "2")
        edge = explicit(self.p)
        self.doc.xref_set_key(edge, "Rect", "[750 1000 800 1100]")
        with fitz.open(stream=self.doc.tobytes()) as copy:
            self.assertFalse(inspect_page(copy[0], quick=True).count)
            self.assertFalse(inspect_page(copy[0]).count)
            self.assertFalse(copy.is_dirty)

    def test_strings_comments_and_inline_image_do_not_create_instructions(self):
        s = "q BT /H 10 Tf (Q ET q \\(nested\\) (ET) BT) Tj ET % Q q\nQ"
        self.assertEqual(len(parse_qq_blocks(s)), 1)
        self.assertEqual(len(parse_bt_et_segments(s)), 1)
        self.assertEqual(len(text_sites(s.encode())), 1)
        for unsafe in (b"BI /W 4 ID (ET) q BT Tf Tj ET Q EI", b"q ((oops)", b"BT 7 Tr [(DRAFT)] TJ ET",
                       b"q BT (hi) Tj ET", b"Q", b"BT <44g> Tj ET", b"BT [<41>] TJ",
                       b"/Span /Property BDC BT (DRAFT) Tj ET EMC", b"/O#43 /Name BDC",
                       b"/Span << /Actual#54ext (Different) >> BDC BT (DRAFT) Tj ET EMC",
                       b'BT (DRAFT) " ET'):
            with self.subTest(unsafe=unsafe), self.assertRaises(UnsupportedStream):
                text_sites(unsafe)

    def test_bt_with_multiple_matrices_and_no_q_wrapper(self):
        p = self.p
        p.insert_text((30, 30), "init")
        content = (b"BT /helv 32 Tf .707 .707 -.707 .707 90 340 Tm (DRAFT) Tj "
                   b"1 0 0 1 50 100 Tm (Body ET Q) Tj ET")
        self.doc.update_stream(p.get_contents()[0], content)
        self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
        self.assertIn("Body ET Q", p.get_text())
        self.assertNotIn(b"DRAFT", p.read_contents())

    def test_quote_operators_keep_spacing_and_hidden_ocr(self):
        for show in (b"(DRAFT) '", b'1 2 (DRAFT) "'):
            p = self.doc.new_page()
            p.insert_text((30, 30), "init")
            raw = (b"BT /helv 38 Tf 0 TL .707 .707 -.707 .707 154 370 Tm " + show +
                   b" 1 0 0 1 60 100 Tm (Public text) Tj 3 Tr 1 0 0 1 70 150 Tm (OCR) Tj ET")
            self.doc.update_stream(p.get_contents()[0], raw)
            before = p.get_texttrace()[1:]
            self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
            self.assertNotIn(b"DRAFT", p.read_contents())
            self.assertIn(b"OCR", p.read_contents())
            def retained(trace):
                return [(s["type"], s["chars"], s["opacity"]) for s in trace]
            self.assertEqual(retained(before), retained(p.get_texttrace()))

    def test_unused_shared_form_not_rewritten_by_a_direct_text_edit(self):
        p = self.p
        with fitz.open() as src:
            put(src.new_page(), "Confidential field")
            p.show_pdf_page(p.rect, src, 0)
        original = p.get_xobjects()
        put(p)
        p.set_contents(p.get_contents()[-1])
        self.assertEqual(remove_watermark_from_stream(self.doc, p), 1)
        self.assertEqual(p.get_xobjects(), original)

    def test_unsupported_or_failed_trial_does_not_rewrite_original(self):
        put(self.p)
        p = self.p
        before = p.read_contents(), p.get_contents(), p.get_text(), p.get_xobjects()
        for limit in (0, 1):
            with patch("privacyguard.utils.watermark_edit._MAX_BYTES", limit):
                self.assertFalse(remove_watermark_from_stream(self.doc, p))
        with patch("privacyguard.utils.watermark_edit._MAX_TRIALS", 0):
            self.assertFalse(remove_watermark_from_stream(self.doc, p))
        self.assertEqual(before, (p.read_contents(), p.get_contents(), p.get_text(), p.get_xobjects()))
