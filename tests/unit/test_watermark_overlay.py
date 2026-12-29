# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Local synthetic layouts. No examples extracted from a case file."""
import unittest
from unittest.mock import patch

import fitz

from privacyguard.utils import watermark as wm, watermark_edit as edit
from tests.unit.test_watermark import put

OFFICE = "贵池区人民检察院"
CUSTOM = "山岚研究小组"
GRID = [(x, y) for y in (232, 512, 792) for x in (78, 390)]


def paper(doc, *, scan=False, blank=False, body_angle=0):
    p = doc.new_page(width=720, height=960)
    if scan:
        image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 160), False)
        image.clear_with(245)
        p.insert_image(p.rect, pixmap=image)
    elif not blank:
        for y in range(64, 905, 112):
            put(p, "Public record and chart data " * 3, x=46, y=y, size=14,
                tone=.1, angle=body_angle)
    return p


def overprint(page, label, *, points=GRID, angle=35, size=26, alpha=.2, tone=.35):
    for x, y in points:
        put(page, label, x=x, y=y, angle=angle, size=size, alpha=alpha, tone=tone)


class LayoutTests(unittest.TestCase):
    def assert_removed(self, doc, page, proof, count):
        quick = wm.inspect_page(page, quick=True)
        self.assertEqual(quick.count, count)
        self.assertFalse(quick.text_proof)
        for manual in (True, False):
            with fitz.open(stream=doc.tobytes()) as work:
                p = work[page.number]
                before = p.read_contents()
                marks = wm.inspect_page(p, manual=manual)
                self.assertFalse(work.is_dirty)
                self.assertEqual(marks.count, count)
                self.assertFalse(marks.uncertain)
                self.assertEqual(before, p.read_contents())
                self.assertNotIn(OFFICE, repr(marks))
                retired = set()
                self.assertEqual(edit.remove_page_marks(work, p, marks, manual=manual,
                                                        retired=retired), count)
                self.assertTrue(retired)
                with fitz.open(stream=work.tobytes(garbage=1)) as reopened:
                    self.assertFalse(any(reopened.xref_is_stream(ref) for ref in retired))
                    self.assertEqual(edit.fingerprint(reopened[page.number]), proof)
                    self.assertFalse(wm.inspect_page(reopened[page.number]).count)

    def assert_kept(self, doc, page):
        data = page.read_contents()
        self.assertFalse(wm.inspect_page(page, quick=True).count)
        self.assertFalse(wm.inspect_page(page, manual=True).count)
        self.assertFalse(wm.remove_watermark_from_stream(doc, page))
        self.assertEqual(data, page.read_contents())

    def test_unlisted_text_on_scans_and_selectable_pages_at_display_rotations(self):
        for label in (OFFICE, CUSTOM, "云海馆藏", "NORTH SECTOR", "青竹", "工坊 / A-127"):
            for rotation in (0, 90, 180, 270):
                with self.subTest(label=label, rotation=rotation), fitz.open() as d:
                    p = paper(d, scan=rotation in (90, 180))
                    p.set_rotation(rotation)
                    proof = edit.fingerprint(p)
                    overprint(p, label)
                    self.assert_removed(d, p, proof, 6)

    def test_same_name_in_text_and_other_graphics_survive(self):
        with fitz.open() as d:
            p = paper(d, scan=True)
            put(p, OFFICE, x=166, y=90, size=36, angle=0, tone=.1)
            put(p, "Other hidden OCR", x=120, y=180, angle=0, render_mode=3)
            p.draw_circle((420, 490), 70, color=(.92, .02, 0), width=4)
            p.draw_polyline([(60, 427), (110, 512), (165, 310)], color=(.09, .15, .44))
            proof = edit.fingerprint(p)
            pixels = p.get_pixmap().samples
            overprint(p, OFFICE, alpha=1, tone=.72)
            self.assert_removed(d, p, proof, 6)
            self.assertEqual(wm.remove_watermark_from_stream(d, p), 6)
            self.assertEqual(p.get_pixmap().samples, pixels)

    def test_staggered_bands_single_axis_and_reversed_angles(self):
        for points in ([(x+offset, y) for y, offset in ((192, 0), (440, 84), (688, 0))
                        for x in (70, 350)], [(260, y) for y in (200, 490, 780)]):
            for angle in (24, -35, 60):
                with self.subTest(angle=angle, count=len(points)), fitz.open() as d:
                    p = paper(d, scan=True)
                    proof = edit.fingerprint(p)
                    overprint(p, CUSTOM, points=points, angle=angle)
                    self.assert_removed(d, p, proof, len(points))

    def test_shared_repeated_form_on_top_of_one_scan(self):
        with fitz.open() as src, fitz.open() as d:
            mark = src.new_page(width=220, height=48)
            put(mark, OFFICE, x=5, y=34, angle=0, size=22, alpha=.23)
            p = paper(d, scan=True)
            proof = edit.fingerprint(p)
            for x, y in GRID:
                p.show_pdf_page(fitz.Rect(x, y-157, x+213, y+5), src, 0, rotate=35)
            self.assert_removed(d, p, proof, 6)
            self.assertIn(OFFICE, mark.get_text())

    def test_no_evidence_from_bare_repetition_or_page_with_same_body_direction(self):
        for blank, angle in ((True, 0), (False, 35), (False, 28)):
            with self.subTest(blank=blank, angle=angle), fitz.open() as d:
                p = paper(d, blank=blank, body_angle=angle)
                overprint(p, OFFICE)
                self.assert_kept(d, p)
        for label in ("示例公司", "某区人民法院", "示例机构"):
            with self.subTest(label=label), fitz.open() as d:
                p = paper(d, body_angle=32)
                overprint(p, label)
                self.assert_kept(d, p)

    def test_two_distinct_passes_do_not_authorize_a_cut_in_another_run(self):
        for scan in (True, False):
            for first in ("示例（" + "0" * 17 + "）", CUSTOM, OFFICE):
                with self.subTest(scan=scan, first=first), fitz.open() as d:
                    p = paper(d, scan=scan)
                    put(p, OFFICE, angle=0, size=32)
                    proof = edit.fingerprint(p)
                    for x, y in GRID:
                        put(p, first, x=x+40, y=y+45, size=20, angle=45, alpha=.19)
                    overprint(p, OFFICE)
                    self.assert_removed(d, p, proof, 12)

    def test_missing_or_extra_copy_outside_page_prohibits_partial_removal(self):
        for label in (OFFICE, CUSTOM, "某地办公公司"):
            for missing in (False, True):
                with self.subTest(label=label, missing=missing), fitz.open() as d:
                    p = paper(d, scan=True)
                    proof = edit.fingerprint(p)
                    outside = [(-234, y) for y in (232, 512, 792)]
                    overprint(p, label, points=GRID+outside[int(missing):])
                    if not missing:
                        self.assert_removed(d, p, proof, 6)
                        continue
                    original = p.read_contents()
                    m = wm.inspect_page(p)
                    self.assertTrue(m.uncertain)
                    self.assertEqual(edit.remove_page_marks(d, p, m), 0)
                    self.assertEqual(original, p.read_contents())

    def test_page_image_bands_count_once_and_only_when_painted_first(self):
        for label in (OFFICE, "示例公司"):
            for on_top in (True, False):
                with self.subTest(label=label, top=on_top), fitz.open() as d:
                    p = paper(d, blank=True)
                    if not on_top:
                        overprint(p, label)
                    band = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 90, 30), False)
                    band.clear_with(244)
                    for y in range(0, 960, 240):
                        p.insert_image((0, y, 720, y+240), pixmap=band)
                    if on_top:
                        proof = edit.fingerprint(p)
                        overprint(p, label)
                        self.assert_removed(d, p, proof, 6)
                    else:
                        self.assert_kept(d, p)
        with fitz.open() as d:
            p = paper(d, blank=True)
            for _ in range(8):
                p.insert_image((0, 0, 720, 240), pixmap=band)
            overprint(p, OFFICE)
            self.assert_kept(d, p)

    def test_repeated_layers_interleaved_lines_and_incomplete_neighbours(self):
        for mode in ("double", "partial", "two", "three", "unrelated", "offset", "graphics"):
            with self.subTest(mode=mode), fitz.open() as d:
                p = paper(d, scan=mode != "graphics")
                if mode == "graphics":
                    for j in range(10):
                        p.draw_circle((60+j*40, 60), 12)
                proof = edit.fingerprint(p)
                for j, (x, y) in enumerate(GRID):
                    put(p, OFFICE, x=x, y=y, size=24, angle=35, alpha=.2)
                    if mode == "graphics":
                        continue
                    if mode in ("double", "partial"):
                        if j or mode == "double":
                            put(p, OFFICE, x=x, y=y, size=24, angle=35, alpha=.2)
                        continue
                    second = "说明文字" if mode == "unrelated" and j == 3 else CUSTOM
                    shift = 8 if j == 4 and mode == "offset" else 0
                    put(p, second, x=x+23+shift, y=y+27, size=19, angle=35, alpha=.2)
                    if mode == "three":
                        put(p, "第三组标注", x=x+45, y=y+52, size=17, angle=35, alpha=.2)
                if mode in ("partial", "unrelated", "offset"):
                    self.assert_kept(d, p)
                else:
                    self.assert_removed(d, p, proof, {"two": 12, "three": 18}.get(mode, 6))

    def test_routine_horizontal_pages_do_not_collect_paint_logs(self):
        with fitz.open() as d:
            p = paper(d)
            with patch("privacyguard.utils.watermark_overlay._paint_log") as log:
                self.assert_kept(d, p)
                log.assert_not_called()

    def test_dividers_colored_panels_and_table_cells_are_different(self):
        for table in (False, True):
            with self.subTest(table=table), fitz.open() as d:
                p = paper(d)
                if table:
                    for x, y in GRID:
                        p.draw_rect((x-35, y-158, x+215, y+38))
                else:
                    p.draw_rect(p.rect, color=None, fill=(1, 1, 1), overlay=False)
                    p.draw_rect((35, 160, 685, 325), color=None, fill=(.9, 1, .9), overlay=False)
                    for y in (10, 362, 426, 490, 554, 644, 905):
                        p.draw_rect((35, y, 685, y+1), color=None, fill=(.7, .8, .8))
                put(p, OFFICE, x=65, y=290, angle=0, size=26, tone=.1)
                proof = edit.fingerprint(p)
                overprint(p, OFFICE)
                if table:
                    self.assert_kept(d, p)
                else:
                    self.assert_removed(d, p, proof, 6)

    def test_no_mark_behind_scan_or_from_unused_image_resource(self):
        for unused in (False, True):
            with fitz.open() as d:
                p = paper(d, blank=True)
                overprint(p, OFFICE)
                before = p.read_contents()
                pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 90, 120), False)
                pix.clear_with(242)
                p.insert_image(p.rect, pixmap=pix)
                if unused:
                    d.update_stream(p.get_contents()[0], before)
                    p.set_contents(p.get_contents()[0])
                self.assert_kept(d, p)

    def test_protect_table_fields_seals_charts_and_nonrepeating_captions(self):
        for label in ("签字日期", "银行账号01234567890123456", "2026年预算", "001234567890",
                      "工作单位", "案号", "签收日期", "预算", "数量", "小计", "签章"):
            with self.subTest(field=label), fitz.open() as d:
                p = paper(d)
                overprint(p, label)
                self.assert_kept(d, p)
        for mode in ("ink", "cluster", "header", "mixed", "table", "missing", "angled", "skew", "vertical"):
            with self.subTest(mode=mode), fitz.open() as d:
                p = paper(d)
                if mode == "ink":
                    for x, y in GRID:
                        p.insert_text((x, y), OFFICE, fontsize=22, fontname="china-s",
                                      color=(.87, .07, .03), fill_opacity=.24,
                                      morph=(fitz.Point(x, y), fitz.Matrix(35)))
                elif mode == "cluster":
                    overprint(p, CUSTOM, points=[(x, y) for x in (240, 330) for y in (350, 420)], size=12)
                elif mode == "header":
                    overprint(p, CUSTOM, points=[(x, 85) for x in (50, 260, 470)], size=14)
                elif mode == "mixed":
                    overprint(p, CUSTOM)
                    put(p, "图例对照", angle=35, size=26, alpha=.2, tone=.35, x=300, y=374)
                elif mode == "table":
                    for x in range(25, 720, 110):
                        p.draw_line((x, 80), (x, 905))
                    for y in range(40, 940, 140):
                        p.draw_line((25, y), (690, y))
                    overprint(p, CUSTOM, size=31)
                elif mode == "missing":
                    overprint(p, CUSTOM, points=GRID[:-1])
                elif mode == "angled":
                    overprint(p, CUSTOM, points=[(57, 196), (436, 401), (290, 703), (113, 877)])
                else:
                    overprint(p, CUSTOM, angle=5 if mode == "skew" else 90)
                self.assert_kept(d, p)

    def test_probe_never_needs_pixels_and_never_writes_rotation(self):
        with fitz.open() as doc:
            p = paper(doc, scan=True)
            overprint(p, OFFICE)
            p.set_rotation(90)
            with fitz.open(stream=doc.tobytes()) as fresh, \
                    patch.object(fitz.Page, "get_pixmap", side_effect=AssertionError), \
                    patch.object(fitz.Page, "set_rotation", side_effect=AssertionError), \
                    patch.object(fitz.Document, "extract_image", side_effect=AssertionError):
                self.assertEqual(wm.inspect_page(fresh[0], quick=True).count, 6)
                self.assertEqual(fresh[0].rotation, 90)
                self.assertFalse(fresh.is_dirty)
