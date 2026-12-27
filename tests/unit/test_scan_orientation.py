# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Verify quarter-turns independently of the installed model or private scans."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np

from privacyguard.ocr.base import OCRResult, CharInfo
from privacyguard.ocr.scan_orientation import (
    ScanFrame, _row_evidence, reading_groups, recognize_with_directions, rotate_edges,
)


def line(turn, offset=4, text="示例文字", score=.99):
    bounds = (2, offset, 22, offset+4)
    box = rotate_edges(bounds, 30, 20, -turn % 360)
    x, y, u, v = box
    return OCRResult(text, [[x, y], [u, y], [u, v], [x, v]], [], .99, "rapidocr", turn, score)


class TestFrame(unittest.TestCase):
    def test_clip_edge_pixels_and_true_origin(self):
        raw = np.zeros((43, 69), np.uint8)
        raw[5:21, 19:53] = 1
        for scale in (1, 1.5, 2, 2.25):
            for angle in range(0, 360, 90):
                frame = ScanFrame(tuple(x / scale for x in (5, 13, 74, 56)), angle)
                region = tuple(x / scale for x in (24, 18, 58, 34))
                ys, xs = np.nonzero(frame.image(raw))
                actual = [(xs.min()+5)/scale, (ys.min()+13)/scale,
                          (xs.max()+6)/scale, (ys.max()+14)/scale]
                np.testing.assert_allclose(frame.to_reading(region), actual, atol=1e-8)
                np.testing.assert_allclose(frame.to_page(actual), region, atol=1e-8)
                np.testing.assert_allclose(frame.to_page(frame.upright), frame.clip)
                self.assertTrue(np.shares_memory(raw, frame.image(raw)))

    def test_turn_boxes_reading_order_and_chars(self):
        for angle in (0, 90, 180, 270):
            shape = (20, 30) if angle % 180 == 0 else (30, 20)
            rec = line(angle)
            rec.chars = [CharInfo("示", rec.box, .95, 0)]
            orig = np.asarray(rec.box)
            frame = ScanFrame((0, 0, shape[1], shape[0]), angle)
            second = line(angle, offset=13)
            rows = frame.rows([second, rec] if angle else [rec, second], shape)
            np.testing.assert_equal(rows[0].box, line(0).box)
            np.testing.assert_equal(rows[0].chars[0].box, line(0).box)
            np.testing.assert_equal(rec.box, orig)

    def test_bad_angle_rejected(self):
        with self.assertRaises(ValueError):
            rotate_edges((0, 1, 2, 3), 5, 6, 33)

    def test_no_page_aspect_heuristic(self):
        for angle in (0, 90, 180, 270):
            for clip in ((0, 0, 800, 100), (0, 0, 100, 800)):
                rows = [line(angle), line(angle, 13)]
                [(frame, same)] = reading_groups(rows, clip)
                self.assertEqual(frame.turn, angle)
                self.assertFalse(frame.uncertain)
                self.assertIs(same, rows)

    def test_single_square_wrap_endpoint_keeps_parent_axis(self):
        glyph = OCRResult("字", [[1, 1], [4, 1], [4, 4], [1, 4]], [], .99, "rapidocr", 0, .99)
        [(frame, rows)] = reading_groups([line(90), line(90, 13), glyph], (0, 0, 20, 30))
        self.assertEqual((frame.turn, len(rows)), (90, 3))

    def test_mixed_or_weak_evidence_is_not_a_page_vote(self):
        groups = reading_groups([line(0), line(180), line(90), line(270)], (0, 0, 30, 30))
        self.assertEqual({f.turn for f, _ in groups}, {0, 90, 180, 270})
        self.assertTrue(all(f.uncertain for f, _ in groups))
        r = line(90)
        r.reading_turn = None
        [(frame, _)] = reading_groups([r], (0, 0, 20, 30))
        self.assertEqual(frame.turn, 90)
        self.assertTrue(frame.uncertain)

    def test_legacy_caller_and_empty_result(self):
        fake = Mock(return_value=[])
        image = np.zeros((7, 8, 3), np.uint8)
        self.assertEqual(recognize_with_directions(fake, image), ([], ()))
        fake.assert_called_once_with(image)
        self.assertEqual(reading_groups([], (0, 0, 8, 7)), [(ScanFrame((0, 0, 8, 7)), [])])

    def test_blank_and_rejected_rows_do_not_shift_votes(self):
        engine = SimpleNamespace(text_score=.6, text_cls=SimpleNamespace(cls_thresh=.9))
        det = SimpleNamespace(boxes=[line(d).box for d in [0, 0, 90, 0]])
        cls = SimpleNamespace(cls_res=[("0", 1.), ("180", .99), ("180", .99), ("180", .9)])
        rec = SimpleNamespace(txts=["  ", "虚", "拟", "拟"], scores=[1., .4, .9, .9])
        self.assertEqual(_row_evidence(engine, det, cls, rec), [("拟", (270, .99)), ("拟", (0, .9))])
        cls.cls_res.pop(0)
        self.assertFalse(_row_evidence(engine, det, cls, rec))
