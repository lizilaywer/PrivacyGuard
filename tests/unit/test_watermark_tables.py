# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Table data and free-running watermarks on the same sheet."""
import unittest
from itertools import product
from unittest.mock import patch

import fitz

from tests.unit.test_watermark_overlay import GRID, OFFICE, edit, overprint, paper, wm


def form(page, drawing):
    if drawing == "bitmap":
        with fitz.open() as bg:
            p = paper(bg, blank=True)
            form(p, "boxes")
            page.insert_image(page.rect, pixmap=p.get_pixmap())
        return
    if drawing == "grid":
        shape = page.new_shape()
        for x in (30, 342, 654):
            shape.draw_line((x, 38), (x, 878))
        for y in (38, 318, 598, 878):
            shape.draw_line((30, y), (654, y))
        shape.finish(color=(0, 0, 0), width=1.6, closePath=False)
        shape.commit()
    for i, (x, y) in enumerate(GRID):
        if drawing == "boxes":
            page.draw_rect((x-35, y-158, x+215, y+38), width=1.6)
        page.insert_text((x-18, y-133), f"Item {i+1}   Review result", fontsize=11)


class TableReview(unittest.TestCase):
    def test_status_and_caption_in_repeated_cells(self):
        for drawing, turn, (text, alpha, tone) in product(
                ("boxes", "grid", "bitmap"), (0, 90, 180, 270),
                (("已核对", 1, .1), ("作废", 1, .12), ("REJECTED", 1, .1),
                 ("样例公司", .21, .4), (OFFICE, .21, .4))):
            with self.subTest(drawing=drawing, turn=turn, text=text), fitz.open() as d:
                p = paper(d, scan=drawing != "bitmap", blank=True)
                form(p, drawing)
                overprint(p, text, size=22, alpha=alpha, tone=tone)
                p.set_rotation(turn)
                with fitz.open(stream=d.tobytes()) as fresh:
                    page = fresh[0]
                    before = page.read_contents()
                    with patch.object(fitz.Page, "get_pixmap", side_effect=AssertionError):
                        probe = wm.inspect_page(page, quick=True)
                        if drawing != "bitmap":
                            self.assertFalse(probe.count)
                    self.assertFalse(wm.inspect_page(page, manual=True).count)
                    self.assertFalse(wm.inspect_page(page).count)
                    self.assertFalse(fresh.is_dirty)
                    self.assertFalse(wm.remove_watermark_from_stream(fresh, page))
                    self.assertEqual(before, page.read_contents())

    def test_mixed_table_and_independent_overlay(self):
        for drawing, angle in product(("boxes", "grid", "bitmap"), (0, 90)):
            with self.subTest(drawing=drawing, angle=angle), fitz.open() as doc:
                p = paper(doc, scan=drawing != "bitmap", blank=True)
                form(p, drawing)
                overprint(p, "签收", alpha=1, tone=.07, size=24)
                p.set_rotation(angle)
                expected = edit.fingerprint(p)
                positions = [(x, y) for y in (92, 372, 652) for x in (72, 383)]
                overprint(p, OFFICE, points=positions, alpha=.22, size=26, angle=40)
                marks = wm.inspect_page(p)
                self.assertEqual(marks.count, 6)
                self.assertEqual(edit.remove_page_marks(doc, p, marks), 6)
                self.assertEqual(edit.fingerprint(p), expected)
                self.assertFalse(wm.inspect_page(p).count)

    def test_peripheral_table_cannot_veto_page_overlay(self):
        for scan in (True, False):
            with fitz.open() as d:
                p = paper(d, scan=scan)
                for x in (510, 605, 695):
                    p.draw_line((x, 650), (x, 942))
                for y in (650, 760, 881, 942):
                    p.draw_line((510, y), (695, y))
                expected = edit.fingerprint(p)
                overprint(p, OFFICE)
                self.assertEqual(wm.inspect_page(p, quick=True).count, 6)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), 6)
                self.assertEqual(edit.fingerprint(p), expected)

    def test_dark_overlay_without_boxes_still_works(self):
        with fitz.open() as d:
            p = paper(d, scan=True)
            expected = edit.fingerprint(p)
            overprint(p, "未知单位", alpha=1, tone=.18)
            self.assertEqual(wm.inspect_page(p, quick=True).count, 6)
            self.assertEqual(wm.remove_watermark_from_stream(d, p), 6)
            self.assertEqual(edit.fingerprint(p), expected)

    def test_borderless_repeated_field_offsets_are_not_watermarks(self):
        for turn in range(0, 360, 90):
            with self.subTest(turn=turn), fitz.open() as doc:
                p = paper(doc, scan=True)
                form(p, "borderless")
                overprint(p, "已核对", alpha=1, tone=.1, size=22)
                p.set_rotation(turn)
                before = p.read_contents()
                self.assertFalse(wm.inspect_page(p, quick=True).count)
                self.assertFalse(wm.remove_watermark_from_stream(doc, p))
                self.assertEqual(before, p.read_contents())
