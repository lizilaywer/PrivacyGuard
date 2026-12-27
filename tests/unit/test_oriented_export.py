# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Exercise reading direction across display, page rotation and actual PDF output."""
import unittest

import fitz
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.utils.pdf_redaction import PdfRedaction
from privacyguard.utils.pdf_sanitize import prepare_pdf_output, verify_pdf_policy
from privacyguard.utils.helpers_pdf import restore_page_data, snapshot_page_data
from privacyguard.utils.pdf_hits import grouped_parts, reading_turn
from privacyguard.utils.review_decisions import decide_pdf_group, pdf_review_rows


def result(angle, pdf_rotation, policy):
    with fitz.open() as orig:
        page = orig.new_page(width=340, height=238)
        page.set_rotation(pdf_rotation)
        w, h = (30, 106) if angle % 180 else (106, 30)
        rect = QRectF(80, 58, w, h)
        hit = dict(rect=rect, replace_text="ABC", reading_turn=angle)
        masks = restore_page_data(snapshot_page_data({0: dict(ocr=[hit], manual=[])}))
        redaction = PdfRedaction(orig, masks, (0., 0., 0.), policy)
        with fitz.open(stream=orig.tobytes(), filetype="pdf") as doc:
            if policy != "raster":
                redaction.apply_vector(doc)
            out = prepare_pdf_output(doc, policy, 144, redaction=redaction)
            data = out.tobytes(garbage=4, deflate=True)
            if out is not doc:
                out.close()
        with fitz.open(stream=data, filetype="pdf") as doc:
            verify_pdf_policy(doc, policy)
            final = doc[0]
            redaction.check_page(final, list(redaction._areas(page)))
            pix = final.get_pixmap(matrix=fitz.Matrix(2, 2))
            raw = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
            x, y, u, v = (int(z*2) for z in rect.getCoords())
            crop = np.rot90(raw[y:v, x:u, 0], angle//90)
            raw = raw.copy()
            raw[y:v, x:u] = 255
            return crop, redaction.report(), final.get_text().strip(), int(raw.min())


class TestOrientationExport(unittest.TestCase):
    def test_label_quarter_turns_pdf_metadata_and_raster(self):
        for policy in ("preserve", "sanitize", "raster"):
            baseline = result(0, 0, policy)[0]
            self.assertGreater((baseline > 200).sum(), 200)
            for angle in range(0, 360, 90):
                for rotation in range(0, 360, 90):
                    with self.subTest(policy=policy, angle=angle, rotation=rotation):
                        crop, warning, text, outside = result(angle, rotation, policy)
                        self.assertFalse(warning)
                        self.assertEqual(text, "" if policy == "raster" else "ABC")
                        self.assertEqual(outside, 255)
                        # Anti-aliasing differs slightly by rotation.
                        self.assertLess(np.abs(crop.astype(float)-baseline).mean(), 9.)

    def test_review_restore_and_draft_keep_one_label_in_reading_direction(self):
        parts = grouped_parts([QRectF(80, 200, 18, 42), QRectF(40, 32, 18, 21)],
                              "甲", status="suggested", rule="测试", reading_turn=90)
        entry = dict(ocr=[], manual=[], _pending=parts)
        for state in ("confirmed", "excluded", "restore"):
            row = next(pdf_review_rows(0, entry))
            self.assertTrue(decide_pdf_group(entry, row, state, "same"))
            entry = restore_page_data(snapshot_page_data({0:entry}))[0]
        self.assertEqual([reading_turn(h) for h in entry["ocr"]], [90, 90])
        self.assertEqual(sum(bool(h["replace_text"]) for h in entry["ocr"]), 1)

    def test_unrecognized_metadata_is_not_a_transform(self):
        for turn in (-45, None, "90", 45.0, True, [], 360):
            self.assertEqual(reading_turn({"reading_turn": turn}), 0)
