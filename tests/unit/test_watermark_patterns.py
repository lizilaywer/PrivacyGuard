# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic stamps, with no customer text or document dependencies."""
import unittest

import fitz

from privacyguard.utils import watermark as wm, watermark_edit as edit
from tests.unit.test_watermark import put
from tests.unit.test_watermark_tiles import fixture, tiles

NUMBER = "01234567890123456"
WRAPPED = "示例（" + NUMBER + "）"
CUSTOM = "查阅副本·演示组/TEST-0742"


class PatternTests(unittest.TestCase):
    def check_grid(self, label, **kw):
        with fitz.open() as src:
            page, before = fixture(src, label=label, **kw)
            visible = sum(page.rect.intersects(line["bbox"]) for line in wm.page_lines(page)
                          if min(map(abs, line["dir"])) > .6)
            self.assertIn(visible, (15, 20))
            src.set_toc([[1, "Demo", 1]])
            data = src.tobytes(garbage=1)
        for manual in (True, False):
            with fitz.open(stream=data, filetype="pdf") as doc:
                page = doc[0]
                quick = wm.inspect_page(page, quick=True)
                full = wm.inspect_page(page, manual=manual)
                self.assertEqual(quick.count, visible)
                self.assertEqual(full.count, quick.count)
                self.assertFalse(full.uncertain)
                self.assertNotIn(NUMBER, repr(full))
                self.assertFalse(doc.is_dirty)
                retired = set()
                self.assertEqual(edit.remove_page_marks(doc, page, full, manual=manual, retired=retired), visible)
                self.assertTrue(retired)
                with fitz.open(stream=doc.tobytes(garbage=1), filetype="pdf") as out:
                    self.assertFalse(any(out.xref_is_stream(ref) for ref in retired))
                    self.assertEqual(edit.fingerprint(out[0]), before)
                    self.assertEqual(out.get_toc(), [[1, "Demo", 1]])
                    self.assertFalse(wm.inspect_page(out[0]).count)

    def test_order_punctuation_typography_and_roles(self):
        for label in (
                WRAPPED, f"示例({NUMBER})", f"【{NUMBER}】示例", f"{NUMBER}（示例）",
                "示例［０１２３４５６７８９０１２３４５６］", "示例：01234-5678-9012-3456",
                "示例律师（执业证号：" + NUMBER + "）", "律师执业证号：" + NUMBER + " / 示例律师",
                "律师：示例 | 执业证书号：" + NUMBER, "律师证号【" + NUMBER + "】示例",
                "示例某（执业证号：" + "0"*15 + "）", "示例某甲 · " + "1"*18):
            with self.subTest(label=label):
                self.check_grid(label)

    def test_repeated_overlay_does_not_need_a_known_name_or_number_format(self):
        for label in (CUSTOM, "内部阅卷专用副本", "核验专用·示例中心", "PRIVATE REVIEW / A-147"):
            with self.subTest(label=label):
                self.check_grid(label, columns=True)

    def test_split_show_operators_and_display_rotation(self):
        for rotation in range(0, 360, 90):
            with self.subTest(rotation=rotation):
                self.check_grid(WRAPPED, columns=True, split=True, rotation=rotation)

    def test_one_text_block_with_many_text_matrices(self):
        with fitz.open() as doc:
            page, proof = fixture(doc, label=WRAPPED)
            data = page.read_contents()
            # Instead of q cm BT ... Tj ET Q per copy, one BT with many Tm.
            prefix, runs = data.split(b"q .70711", 1)
            head = b"BT /china-ss 30 Tf .70711"
            runs = runs.replace(b" cm BT /china-ss 30 Tf ", b" Tm ")
            runs = runs.replace(b" Tj ET Q\nq .70711", b" Tj\n.70711")
            doc.update_stream(page.get_contents()[0], prefix + head + runs.replace(b" Tj ET Q", b" Tj ET"))
            self.assertEqual(wm.inspect_page(page).count, 15)
            self.assertEqual(wm.remove_watermark_from_stream(doc, page), 15)
            self.assertEqual(edit.fingerprint(page), proof)

    def test_faded_central_credential_but_not_a_header_or_small_caption(self):
        for size, y, expected in ((24, 610, 1), (17, 465, 0), (24, 290, 0)):
            with self.subTest(size=size, y=y), fitz.open() as doc:
                p = doc.new_page()
                put(p, WRAPPED, size=size, y=y, x=110, tone=.2, alpha=.2)
                self.assertEqual(wm.inspect_page(p, quick=True).count, expected)
                self.assertEqual(wm.remove_watermark_from_stream(doc, p), expected)

    def test_scaled_merged_pages_need_a_complete_overlay_for_small_text(self):
        with fitz.open() as src:
            fixture(src, label=WRAPPED)
            for scale in (.25, .35, .45, .5, 1.):
                with self.subTest(scale=scale), fitz.open() as doc:
                    p = doc.new_page(width=1900*scale, height=2670*scale)
                    p.show_pdf_page(p.rect, src, 0)
                    marks = wm.inspect_page(p)
                    self.assertEqual(wm.inspect_page(p, quick=True).count, 15)
                    self.assertEqual(edit.remove_page_marks(doc, p, marks), 15)
                    self.assertIn("Visible source", p.get_text())
                    self.assertEqual(len(wm.page_lines(p)), 3)
            self.assertEqual(wm.inspect_page(src[0]).count, 15)
        with fitz.open() as doc:
            p = doc.new_page()
            for x in (40, 275):
                for y in (225, 560):
                    put(p, WRAPPED, x=x, y=y, size=11, alpha=.2)
            self.assertFalse(wm.inspect_page(p, quick=True).count)
            self.assertFalse(wm.remove_watermark_from_stream(doc, p))

    def test_wide_glyphs_can_reach_the_last_shifted_column(self):
        # Full-width digits have a wider bounding box. The outer column
        # now touches the edge, though its origin is outside the paper.
        with fitz.open() as doc:
            p = doc.new_page(width=1240, height=1754)
            p.insert_text((64, 170), "KEEP")
            proof = edit.fingerprint(p)
            for x in (-290, 131, 526, 920, 1315):
                for y in (-263, 131, 526, 920, 1315, 1709):
                    put(p, "示例（０１２３４５６７８９０１２３４５６）", x=x, y=1754-y,
                        size=20, angle=-45, alpha=.15)
            self.assertEqual(wm.inspect_page(p, quick=True).count, 20)
            self.assertEqual(wm.remove_watermark_from_stream(doc, p), 20)
            self.assertEqual(proof, edit.fingerprint(p))

    def test_uniform_overprints_require_every_cell_and_every_copy(self):
        for change in ("none", "lost", "hole", "misaligned"):
            with self.subTest(change=change), fitz.open() as doc:
                p = doc.new_page()
                put(p, WRAPPED, x=52, y=161, size=15, angle=0)
                proof = edit.fingerprint(p)
                for x in (35, 164, 307, 457):
                    for y in (93, 288, 461, 632, 798):
                        corner = x == 35 and y == 93
                        if change == "hole" and corner:
                            continue
                        for _ in range(1 if change == "lost" and corner else 2):
                            put(p, WRAPPED, x=x - (30 if change == "misaligned" and corner else 0),
                                y=y, size=21, tone=.26, alpha=.5, angle=-45)
                old = p.read_contents()
                expected = 20 if change == "none" else 0
                self.assertEqual(wm.inspect_page(p, quick=True).count, expected)
                self.assertEqual(wm.remove_watermark_from_stream(doc, p), expected)
                if expected:
                    self.assertEqual(edit.fingerprint(p), proof)
                else:
                    self.assertEqual(p.read_contents(), old)

    def test_small_unrelated_hidden_ocr_is_not_a_license(self):
        with fitz.open() as doc:
            p = doc.new_page(width=1900, height=2670)
            put(p, "示例条目123456789", x=220, y=610, angle=0, render_mode=3)
            proof = edit.fingerprint(p)
            tiles(p, label=WRAPPED)
            self.assertEqual(wm.remove_watermark_from_stream(doc, p), 15)
            self.assertEqual(edit.fingerprint(p), proof)

    def test_known_tiled_labels_without_overscan_still_work(self):
        with fitz.open() as doc:
            p = doc.new_page(width=1500, height=1500)
            for x in (160, 620, 1080):
                for y in (350, 800, 1250):
                    put(p, "DRAFT", x=x, y=y, alpha=.15, size=20)
            self.assertEqual(wm.inspect_page(p, quick=True).count, 9)
            self.assertEqual(wm.remove_watermark_from_stream(doc, p), 9)

    def test_fields_are_protected_even_on_a_repeated_background(self):
        for label in ("银行账号（" + NUMBER + "）", "合同[" + NUMBER + "]", "签字日期",
                      "档案" + NUMBER, "身份证号：" + NUMBER, NUMBER, "判决书", "2026年预算"):
            with self.subTest(label=label), fitz.open() as doc:
                page, _ = fixture(doc, label=label)
                original = page.read_contents()
                self.assertEqual(wm.inspect_page(page, quick=True).count, 0)
                self.assertEqual(wm.remove_watermark_from_stream(doc, page), 0)
                self.assertEqual(page.read_contents(), original)

    def test_faint_regular_table_without_off_sheet_proof_stays(self):
        with fitz.open() as doc:
            for label in (CUSTOM, "内部阅卷专用副本", "合议庭组别"):
                page = doc.new_page(width=1500, height=1500)
                for x in (160, 620, 1080):
                    for y in (350, 800, 1250):
                        put(page, label, x=x, y=y, alpha=.15, size=25)
                self.assertFalse(wm.inspect_page(page).count)
                self.assertFalse(wm.remove_watermark_from_stream(doc, page))

    def test_no_permission_from_one_dark_or_unrelated_caption(self):
        for label in (WRAPPED, CUSTOM, "示例律师（执业证号：" + NUMBER + "）"):
            with self.subTest(label=label), fitz.open() as doc:
                page = doc.new_page()
                put(page, label, x=50, y=500, size=27, tone=.1)
                self.assertFalse(wm.inspect_page(page, quick=True).count)
                self.assertFalse(wm.remove_watermark_from_stream(doc, page))

    def test_fragments_are_vetoes_even_with_different_punctuation(self):
        for fragment in ("示例", "（示例）", "示例（01234567）", "01234567", "【01234-56789】",
                         "示例律师·执业证号：01234", "（" + NUMBER + "）",
                         "示例【" + NUMBER + "】"):
            with self.subTest(fragment=fragment), fitz.open() as doc:
                p, _ = fixture(doc, label=WRAPPED)
                put(p, fragment, x=-1200, y=550, alpha=.15)
                original = p.read_contents()
                self.assertTrue(wm.inspect_page(p).uncertain)
                self.assertFalse(wm.remove_watermark_from_stream(doc, p))
                self.assertEqual(original, p.read_contents())

    def test_only_hidden_or_off_page_identity_is_reported(self):
        for x, mode in ((-1100, 0), (90, 3)):
            with fitz.open() as doc:
                p = doc.new_page()
                put(p, WRAPPED, x=x, size=25, alpha=.15, render_mode=mode)
                self.assertTrue(wm.inspect_page(p, manual=True).uncertain)
                self.assertFalse(wm.inspect_page(p, quick=True).count)

    def test_same_horizontal_text_preserved_and_approval_bound_to_exact_glyphs(self):
        with fitz.open() as doc:
            p = doc.new_page(width=1900, height=2670)
            put(p, WRAPPED, angle=0, x=86, y=210, tone=.1)
            proof = edit.fingerprint(p)
            tiles(p, label=WRAPPED)
            marks = wm.inspect_page(p)
            self.assertEqual(marks.count, 15)
            with fitz.open() as other:
                q, _ = fixture(other, label=f"示例({NUMBER})")
                self.assertNotEqual(wm.inspect_page(q), marks)
                with self.assertRaises(ValueError):
                    edit.remove_page_marks(other, q, marks)
            self.assertEqual(edit.remove_page_marks(doc, p, marks), 15)
            self.assertEqual(edit.fingerprint(p), proof)

    def test_one_missing_hidden_or_differently_styled_stamp_blocks_partial_success(self):
        for change in ("missing", "same", "hidden", "colored"):
            with self.subTest(change=change), fitz.open() as doc:
                page, _ = fixture(doc, label=WRAPPED, missing=change == "missing")
                if change != "missing":
                    put(page, WRAPPED, x=260, y=560, size=22,
                        tone=0, alpha=1 if change == "colored" else .2,
                        render_mode=3 if change == "hidden" else 0)
                original = page.read_contents()
                self.assertFalse(wm.remove_watermark_from_stream(doc, page))
                self.assertEqual(page.read_contents(), original)
