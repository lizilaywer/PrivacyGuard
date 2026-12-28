# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Deterministic, synthetic checks for supplementary watermark OCR."""

import re
import unittest

import cv2
import numpy as np

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.line_wrap import WrapMatcher
from privacyguard.ocr.scan_lines import MeasuredBox
from privacyguard.ocr.watermark_read import ReadPass, read_interference


def _page(*, count=8, ink=27, pitch=44, mark=False, columns=False):
    """Printed strokes with no font or machine-local sample dependency."""
    a = np.full((count*pitch + 30, 640, 3), 255, np.uint8)
    for row in range(count):
        y = 15 + row*pitch
        for j in range(24):
            if columns and j in (11, 12):
                continue
            x = 54 + j*22
            cv2.rectangle(a, (x, y), (x+16, y+16), (ink,)*3, 1)
            cv2.line(a, (x+8, y), (x+8, y+16), (ink,)*3)
            cv2.line(a, (x, y+8), (x+16, y+8), (ink,)*3)
    if mark:
        layer = a.copy()
        for x, y in [(85, 312), (212, 227), (335, 140), (465, 54)]:
            cv2.line(layer, (x, y), (x+56, y+28), (36, 54, 154), 18)
            cv2.line(layer, (x, y), (x+28, y-42), (36, 54, 154), 18)
        a = cv2.addWeighted(layer, .36, a, .64, 0)
    return a


def _prior(index, *, score=.99, x=52, right=582, slope=0):
    y = 14 + index*44
    return OCRResult("原文" * 12,
                     [(x, y), (right, y+slope), (right, y+slope+19), (x, y+19)],
                     [], score, "rapidocr", 0)


class _Reader:
    def __init__(self):
        self.crops = []
        self.batches = []

    def recognize_lines(self, crops):
        self.crops.extend(crops)
        self.batches.append(len(crops))
        return [("正文" * round((crop.shape[1]-4) / 44), .97) for crop in crops]


def _scan(a, engine, *, records=(), deep=False, max_rows=None):
    return read_interference(a, records, engine, lambda: False, deep=deep, max_rows=max_rows)


class WatermarkReadTests(unittest.TestCase):
    def test_clean_page_never_calls_recognizer_even_with_slanted_signature(self):
        reader = _Reader()
        prior = [_prior(0), _prior(1), _prior(2, slope=270)]
        self.assertIsNone(_scan(_page(), reader, records=prior))
        self.assertIsNone(_scan(_page(ink=119), reader))
        self.assertEqual(reader.crops, [])

    def test_suspicious_image_with_complete_first_pass_never_overwrites_or_repeats(self):
        reader = _Reader()
        prior = [_prior(i) for i in range(8)]
        expected = repr(prior)
        result = _scan(_page(mark=True), reader, records=prior)
        self.assertIsNotNone(result)
        self.assertEqual((result.rows, result.used), ([], 0))
        self.assertEqual(repr(prior), expected)
        self.assertEqual(reader.crops, [])

    def test_missing_and_low_confidence_rows_and_diagonal_overlay(self):
        prior = [_prior(i) for i in [0, 2, 4, 6]]
        prior += [_prior(3, score=.54), _prior(5, right=340), _prior(7, slope=190)]
        reader = _Reader()
        result = _scan(_page(mark=True), reader, records=prior)
        self.assertEqual(result.used, 4)
        self.assertEqual(len(result.rows), 4)
        self.assertEqual([round((q.box[0][1]-14)/44) for q in result.rows], [1, 3, 5, 7])
        self.assertTrue(all(isinstance(q.box, MeasuredBox) for q in result.rows))

    def test_omitted_primary_rows_form_barriers_in_display_units(self):
        prior = [_prior(i) for i in (1, 3, 5, 7)]
        result = _scan(_page(mark=True), _Reader(), records=prior)
        self.assertEqual(len(result.rows), 4)
        rules = result.dividers(2, (11, 31, 331, 222))
        for i in (1, 3, 5):
            self.assertIn((31 + (23.5 + i*44)/2, 37, 302), rules)

    def test_missing_intervening_line_cannot_create_a_false_wrap(self):
        reader = _Reader()
        reader.recognize_lines = lambda crops: [
            ("甲"*23 + "提", .96), ("乙"*24, .3), ("交" + "丙"*23, .95)]
        result = _scan(_page(count=3, pitch=18), reader, deep=True)
        lines = [(row.box, row.text, []) for row in result.rows]
        self.assertEqual(len(lines), 2)
        matcher = WrapMatcher([("提交", re.compile("提交"))])

        def locate(row, _start, _end):
            return row.rect

        # Geometrically close enough to match without the omitted line.
        self.assertEqual(len(matcher.image(lines, (0, 0, 640, 84), 1, locate)), 1)
        self.assertEqual(matcher.image(lines, (0, 0, 640, 84), 1, locate,
                                       dividers=result.dividers(1)), [])

    def test_sparse_label_in_the_gap_blocks_wrap_but_blank_space_does_not(self):
        matcher = WrapMatcher([("提交", re.compile("提交"))])
        for label in (True, False):
            with self.subTest(label=label):
                image = _page(count=3, pitch=18)
                # A lone glyph between the two long lines is well below the
                # density needed to trigger OCR, but it still separates them.
                image[33:50, 75 if label else 0:] = 255
                image[39:41, 280:282] = 30
                reader = _Reader()
                reader.recognize_lines = lambda crops: [
                    ("甲"*23 + "提", .96), ("交" + "丙"*23, .95)]
                result = _scan(image, reader, deep=True)
                self.assertEqual(result.used, 2)
                lines = [(row.box, row.text, []) for row in result.rows]
                matches = matcher.image(lines, (0, 0, 640, 84), 1, lambda row, *_: row.rect,
                                        dividers=result.dividers(1))
                self.assertEqual(len(matches), 0 if label else 1)

    def test_cumulative_row_limits(self):
        for deep, maximum, expected in [(False, None, 4), (False, 12, 4), (False, 2, 2),
                                        (False, 0, 0), (True, 3, 3), (True, 0, 0)]:
            with self.subTest(deep=deep, maximum=maximum):
                reader = _Reader()
                result = _scan(_page(mark=True), reader, deep=deep, max_rows=maximum)
                self.assertEqual((result.used, len(reader.crops)), (expected, expected))
                self.assertTrue(result.limited)

    def test_deep_scan_preserves_rgb_source_including_overprinted_rows(self):
        for image in (_page(), _page(mark=True), _page(ink=145, pitch=21)):
            with self.subTest(pitch=image.shape[0]):
                expected = image.copy()
                reader = _Reader()
                result = _scan(image, reader, deep=True)
                self.assertEqual(result.angle, 0)
                self.assertEqual(len(result.rows), 8)
                self.assertEqual(reader.batches, [6, 2])
                self.assertEqual(result.used, 8)
                self.assertFalse(result.limited)
                for row, crop in zip(result.rows, reader.crops):
                    x, y = row.box[0]
                    r, b = row.box[2]
                    self.assertTrue(np.array_equal(expected[y:b, x:r], crop[2:-2, 2:-2]))
                    crop.fill(0)
                self.assertTrue(np.array_equal(image, expected))
                self.assertTrue(np.array_equal(result.image, expected))

    def test_deep_scan_gutters_and_vertical_rulings_are_never_bridged(self):
        for thickness in (0, 1, 3, 7):
            image = _page(columns=not thickness)
            if thickness:
                cv2.line(image, (315, 0), (315, image.shape[0]-1), (95,)*3, thickness)
            result = _scan(image, _Reader(), deep=True)
            self.assertEqual(len(result.rows), 16)
            for row in result.rows:
                self.assertTrue(row.box[2][0] <= 315 or row.box[0][0] > 315)

    def test_high_resolution_stems_are_not_column_separators(self):
        image = cv2.resize(_page(mark=True), None, fx=3, fy=3)
        reader = _Reader()
        reader.recognize_lines = lambda crops: [("正文" * 12, .97)] * len(crops)
        result = _scan(image, reader, deep=True)
        self.assertEqual(len(result.rows), 8)
        self.assertTrue(all(q.box[2][0] - q.box[0][0] > 1500 for q in result.rows))

    def test_skew_both_signs_noncontiguous_input(self):
        clean = _page(mark=True)
        h, w = clean.shape[:2]
        for tilt in (-1.6, 1.6):
            m = cv2.getRotationMatrix2D((w/2, h/2), tilt, 1)
            rotated = cv2.warpAffine(clean, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=(255,)*3)
            image = np.rot90(np.ascontiguousarray(np.rot90(rotated, 3)))
            self.assertFalse(image.flags.c_contiguous)
            result = _scan(image, _Reader(), deep=True)
            self.assertAlmostEqual(result.angle, -tilt, delta=.15)
            self.assertEqual(len(result.rows), 8)
            self.assertTrue(np.array_equal(image, rotated))

    def test_mapping_projects_all_four_corners_and_clips_to_source(self):
        for angle in (0, -2, 2):
            result = ReadPass(_page(), [], angle)
            h, w = result.image.shape[:2]
            m = cv2.invertAffineTransform(cv2.getRotationMatrix2D((w/2, h/2), angle, 1))
            corners = np.array([[[11., 10.], [140., 10.], [140., 30.], [11., 30.]]])
            points = cv2.transform(corners, m)[0]
            actual = result.to_source((11, 10, 140, 30))
            expected = np.clip((*points.min(axis=0), *points.max(axis=0)), 0, (w, h, w, h))
            np.testing.assert_allclose(actual, expected)
            self.assertEqual(result.to_source((0, 0, w, h)), (0, 0, w, h))
            with self.assertRaises(ValueError):
                result.to_source((1, 2, float("nan"), 3))
            with self.assertRaises(ValueError):
                result.to_source((-60, -60, -45, -45))

    def test_limits_before_allocation_and_after_one_batch(self):
        reader = _Reader()
        huge = np.broadcast_to(np.zeros(3, np.uint8), (3001, 2000, 3))
        self.assertIsNone(_scan(huge, reader))
        self.assertTrue(_scan(huge, reader, deep=True).limited)
        self.assertTrue(_scan(_page(), object(), deep=True).limited)
        self.assertEqual(reader.crops, [])
        with self.assertRaises(InterruptedError):
            read_interference(_page(), (), reader, lambda: bool(reader.crops), deep=True)
        self.assertEqual(reader.batches, [6])

    def test_incomplete_recognition_cannot_be_a_success(self):
        bad = _Reader()
        bad.recognize_lines = lambda crops: []
        with self.assertRaises(ValueError):
            _scan(_page(), bad, deep=True)
        bad.recognize_lines = lambda crops: [("错误", .72)] * len(crops)
        result = _scan(_page(), bad, deep=True)
        self.assertTrue(result.limited)
        self.assertEqual(result.rows, [])
        self.assertEqual(result.used, 8)
