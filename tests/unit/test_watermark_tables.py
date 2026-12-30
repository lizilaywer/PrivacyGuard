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
    def test_identical_run_split_between_fields_and_free_overlay(self):
        # Half the positions are in the form. Keep an ambiguous run only
        # when three different cells independently pair with their captions.
        for mode, turn in product(("paired", "outside", "two", "shift", "different"), (0, 90)):
            with self.subTest(mode=mode, turn=turn), fitz.open() as d:
                p = paper(d, scan=True)
                for i, (x, y) in enumerate(GRID[::2]):
                    if i < 2 or mode != "two":
                        p.draw_rect((x-35, y-158, x+215, y+38), width=1.6)
                    dx = 218 if mode == "outside" else (i*24 if mode == "shift" else 0)
                    p.insert_text((x+dx, y-133), f"Item {i+1}", fontsize=11)
                for x, y in GRID[1::2]:
                    p.insert_text((x-15, y-24), "Separate body text", fontsize=11)
                p.set_rotation(turn)
                before = edit.fingerprint(p)
                overprint(p, "已核对", points=GRID[::2], size=22)
                if mode == "different":
                    before = edit.fingerprint(p)
                overprint(p, OFFICE if mode == "different" else "已核对",
                          points=GRID[1::2], size=24 if mode == "different" else 22)
                if mode == "paired":
                    before = edit.fingerprint(p)
                count = {"paired": 0, "different": 3}.get(mode, 6)
                for opts in ({"quick": True}, {}, {"manual": True}):
                    self.assertEqual(wm.inspect_page(p, **opts).count, count)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), count)
                with fitz.open(stream=d.tobytes(garbage=1)) as out:
                    self.assertEqual(edit.fingerprint(out[0]), before)

    def test_paired_pale_status_and_independent_overlay(self):
        # A fixed field/status pairing matters even when the form has no border
        # and the label matches a traditional watermark or organization suffix.
        crossing = [(x, y) for y in (92, 372, 652) for x in (72, 383)]
        for scan, turn, word, overlay in product(
                (False, True), (0, 90, 180, 270), ("已核对", "样例公司", "草稿"), (False, True)):
            with self.subTest(scan=scan, turn=turn, word=word, overlay=overlay), fitz.open() as d:
                p = paper(d, blank=True, scan=scan)
                form(p, "borderless")
                overprint(p, word, size=22, alpha=.21 if turn % 180 else 1, tone=.67)
                p.set_rotation(turn)
                before = edit.fingerprint(p)
                if overlay:
                    overprint(p, OFFICE, points=crossing, alpha=.22, size=26, angle=40)
                expected = 6 if overlay else 0
                with patch.object(fitz.Page, "get_pixmap", side_effect=AssertionError):
                    self.assertEqual(wm.inspect_page(p, quick=True).count, expected)
                for manual in (False, True):
                    self.assertEqual(wm.inspect_page(p, manual=manual).count, expected)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), expected)
                with fitz.open(stream=d.tobytes(garbage=1)) as out:
                    self.assertEqual(edit.fingerprint(out[0]), before)

    def test_skewed_vector_boxes_without_nearby_captions(self):
        for turn, skew in ((0, 1.1), (90, -2.5), (180, -.9), (270, 1.9)):
            with self.subTest(turn=turn, skew=skew), fitz.open() as d:
                p = paper(d, blank=True)
                p.insert_text((35, 36), "Review results")
                for x, y in GRID:
                    p.draw_rect((x-35, y-158, x+215, y+38), width=1.6,
                                morph=(fitz.Point(x, y), fitz.Matrix(skew)))
                overprint(p, "已核对", size=22, alpha=.21)
                p.set_rotation(turn)
                before = p.read_contents()
                with patch.object(fitz.Page, "get_pixmap", side_effect=AssertionError):
                    self.assertFalse(wm.inspect_page(p, quick=True).count)
                self.assertFalse(wm.remove_watermark_from_stream(d, p))
                self.assertEqual(p.read_contents(), before)

    def test_pairing_does_not_override_crossed_rules_or_off_sheet_extension(self):
        for outside in (True, False):
            with self.subTest(outside=outside), fitz.open() as d:
                p = paper(d, blank=True)
                form(p, "borderless")
                positions = list(GRID)
                if outside:
                    positions.extend([(-234, y) for y in (232, 512, 792)])
                else:
                    for x in (30, 110, 342, 422, 654):
                        p.draw_line((x, 38), (x, 878))
                    for y in (38, 318, 598, 878):
                        p.draw_line((30, y), (654, y))
                before = edit.fingerprint(p)
                overprint(p, "示例外印", points=positions, size=22)
                self.assertEqual(wm.inspect_page(p, quick=True).count, 6)
                self.assertEqual(wm.remove_watermark_from_stream(d, p), 6)
                self.assertEqual(edit.fingerprint(p), before)

    def test_skewed_scanned_cells_and_free_overlay_are_separated(self):
        # A slight scan skew breaks straight horizontal and vertical runs.
        import cv2
        import numpy as np
        with fitz.open() as bg:
            form(paper(bg, blank=True), "boxes")
            scale = fitz.Matrix(1.6, 1.6)
            pix = bg[0].get_pixmap(matrix=scale, colorspace=fitz.csGRAY)
        gray = np.frombuffer(pix.samples_mv, np.uint8).reshape(pix.height, pix.width)
        size = (pix.width, pix.height)
        positions = [(x, y) for y in (92, 372, 652) for x in (72, 383)]
        for skew, turn in ((.4, 0), (1.25, 90), (-2.5, 180), (-1.1, 270)):
            rotation = cv2.getRotationMatrix2D((size[0] / 2, size[1] / 2), skew, 1)
            image = cv2.warpAffine(gray, rotation, size, borderValue=255)
            muted = cv2.GaussianBlur(image, (3, 3), .6)
            data = cv2.imencode(".jpg", muted, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()
            for overlay in (False, True):
                with self.subTest(skew=skew, turn=turn, overlay=overlay), fitz.open() as d:
                    p = paper(d, blank=True)
                    p.insert_image(p.rect, stream=data)
                    p.set_rotation(turn)
                    overprint(p, "信息已登记", size=22, alpha=.21, tone=.4)
                    proof = edit.fingerprint(p)
                    if overlay:
                        overprint(p, OFFICE, points=positions, alpha=.22, size=26, angle=40)
                    with patch.object(fitz.Page, "get_pixmap", side_effect=AssertionError):
                        wm.inspect_page(p, quick=True)
                    for manual in (True, False):
                        self.assertEqual(wm.inspect_page(p, manual=manual).count, 6 if overlay else 0)
                    self.assertEqual(wm.remove_watermark_from_stream(d, p), 6 if overlay else 0)
                    self.assertEqual(edit.fingerprint(p), proof)
                    self.assertFalse(wm.inspect_page(p, manual=True).count)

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
