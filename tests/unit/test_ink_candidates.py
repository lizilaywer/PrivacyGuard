# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Review-only seal and signature probes. All shapes are synthetic."""

import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
from PyQt6.QtCore import QRectF

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.ink_candidates import is_signature_label, seal_candidates, signature_candidates
from privacyguard.ocr.scan_orientation import ScanFrame
from privacyguard.utils.exceptions import OCRInspectionError


def blank():
    return np.full((400, 510, 3), 255, np.uint8)


def stamp(image, x=320, y=130, color=(230, 235, 250), *, decorated=True):
    cv2.circle(image, (x, y), 58, color, 3)
    if decorated:
        for theta in np.arange(20) * np.pi / 10:
            xx = x + round(np.cos(theta) * 40)
            yy = y + round(np.sin(theta) * 40)
            cv2.rectangle(image, (xx-3, yy-4), (xx+3, yy+4), color, 2)
        cv2.line(image, (x-15, y), (x+15, y), color, 2)


def mark_bounds(image, scale, origin):
    yy, xx = np.nonzero(image[:, :, 0] < 250)
    return QRectF(origin[0]+xx.min()/scale, origin[1]+yy.min()/scale,
                  (xx.max()-xx.min()+1)/scale, (yy.max()-yy.min()+1)/scale)


class FaintSeals(unittest.TestCase):
    def test_scaled_rotated_does_not_mutate_and_covers_ink(self):
        image = blank()
        stamp(image)
        original = image.copy()
        origin = (-3.25, 7.5)
        for n in range(4):
            rotated = np.rot90(image, n)
            for scale in (1., 1.5, 2.):
                with self.subTest(turn=n, scale=scale):
                    boxes = seal_candidates(rotated, scale, page_origin=origin)
                    self.assertEqual(len(boxes), 1)
                    self.assertTrue(boxes[0].contains(mark_bounds(rotated, scale, origin)))
        np.testing.assert_array_equal(image, original)

    def test_tilt_blur_and_jpeg(self):
        image = blank()
        stamp(image, color=(224, 226, 250))
        matrix = cv2.getRotationMatrix2D((320, 130), 2.4, 1)
        tilted = cv2.warpAffine(image, matrix, (510, 400), borderValue=(255, 255, 255))
        blurred = cv2.GaussianBlur(image, (7, 7), 1.2)
        jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 65])[1]
        for variant in (tilted, blurred, cv2.imdecode(jpeg, cv2.IMREAD_COLOR)):
            boxes = seal_candidates(variant, 1)
            self.assertEqual(len(boxes), 1)
            self.assertTrue(boxes[0].contains(320, 130))

    def test_blank_gray_plain_circle_circled_year_or_dot(self):
        self.assertFalse(seal_candidates(blank(), 1))
        for color in ((100, 100, 100), (235, 35, 35)):
            image = blank()
            stamp(image, color=color)
            self.assertFalse(seal_candidates(image, 1))
        image = blank()
        stamp(image, color=(28, 20, 200), decorated=False)
        self.assertFalse(seal_candidates(image, 1))
        cv2.putText(image, "2026", (276, 137), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
        self.assertFalse(seal_candidates(image, 1))
        cv2.circle(image, (100, 100), 40, (40, 40, 175), -1)
        self.assertFalse(seal_candidates(image, 1))

    def test_two_seals_existing_and_partial_print(self):
        image = blank()
        stamp(image)
        stamp(image, x=150, y=300)
        self.assertEqual(len(seal_candidates(image, 1)), 2)
        existing = [QRectF(245, 50, 150, 150), QRectF(134, 280, 32, 40)]
        other = seal_candidates(image, 1, existing=existing)
        self.assertEqual(len(other), 1)
        self.assertTrue(other[0].contains(150, 300))

    def test_large_preview_uses_actual_axis_scales(self):
        image = blank()
        stamp(image)
        large = cv2.resize(image, (2013, 1561))
        boxes = seal_candidates(large, 2)
        self.assertEqual(len(boxes), 1)
        self.assertTrue(boxes[0].contains(mark_bounds(large, 2, (0, 0))))

    def test_failures_reach_worker(self):
        image = blank()
        stamp(image)
        with self.assertRaises(ValueError):
            seal_candidates(image, 0)
        with patch.object(cv2, "findContours", side_effect=cv2.error()), self.assertRaises(cv2.error):
            seal_candidates(image, 1)

    def test_only_a_real_extra_seal_exceeds_page_budget(self):
        image = np.full((640, 800, 3), 255, np.uint8)
        for i in range(16):
            stamp(image, x=80 + 160*(i % 4), y=80 + 160*(i // 4))
        issues = []
        self.assertEqual(len(seal_candidates(image, 1, on_issue=issues.append)), 16)
        self.assertEqual(issues, [])
        stamp(image, x=720, y=80)
        self.assertEqual(len(seal_candidates(image, 1, on_issue=issues.append)), 16)
        self.assertEqual(len(issues), 1)
        self.assertIn("未完成", issues[0])


def signature(color=(35, 35, 35)):
    image = blank()
    points = np.int32([(123, 135), (155, 121), (142, 151), (147, 114), (171, 150),
                       (203, 114), (194, 146), (224, 130), (230, 128)])
    cv2.polylines(image, [points], False, color, 2)
    return image


class SignatureFields(unittest.TestCase):
    label = QRectF(22, 122, 82, 20)
    quad = [(22, 122), (104, 122), (104, 142), (22, 142)]
    native = [(label, "经办人签字：")]

    def test_label_boundary(self):
        for label in ("签 名", "承办人（签字）：", "经办人:", "签署人", "签  收人："):
            self.assertTrue(is_signature_label(label))
        for text in ("请在此签字后交回", "本人已知悉本协议所列事项并确认签字生效", "日期", "申请人", ""):
            self.assertFalse(is_signature_label(text))

    def test_native_ink_colors_and_handprint_overlap(self):
        for color in ((24, 24, 24), (143, 64, 24), (133, 133, 133)):
            image = signature(color)
            ink = mark_bounds(image, 1, (0, 0))
            boxes = signature_candidates(image, 1, lines=self.native)
            self.assertEqual(len(boxes), 1)
            self.assertTrue(boxes[0].contains(ink))
            self.assertFalse(boxes[0].intersects(self.label))
            partial = boxes[0].adjusted(0, 0, -1, 0)
            self.assertEqual(signature_candidates(image, 1, lines=self.native, existing=[partial]), boxes)
            self.assertFalse(signature_candidates(image, 1, lines=self.native, existing=boxes))

    def test_cached_oriented_scan_and_page_origin(self):
        origin = (8.5, -3.25)
        for turn in (0, 90, 180, 270):
            image = np.rot90(signature(), -turn // 90)
            scale = 1.5
            frame = ScanFrame((origin[0], origin[1], origin[0]+image.shape[1]/scale,
                               origin[1]+image.shape[0]/scale), turn)
            row = (frame, self.quad, "签字：")
            engine = Mock()
            boxes = signature_candidates(image, scale, page_origin=origin,
                                         lines=[row, row], ocr_engine=engine)
            self.assertEqual(len(boxes), 1)
            self.assertTrue(boxes[0].contains(mark_bounds(image, scale, origin)))
            engine.recognize.assert_not_called()

    def test_embedded_image_with_offset(self):
        origin = (12.5, 9.5)
        image = cv2.copyMakeBorder(signature(), 25, 0, 35, 0, cv2.BORDER_CONSTANT,
                                   value=(255, 255, 255))
        clip = (47.5, 34.5, 557.5, 434.5)
        boxes = signature_candidates(image, 1, page_origin=origin, lines=[(clip, self.quad, "签名")])
        self.assertEqual(len(boxes), 1)
        self.assertTrue(boxes[0].contains(mark_bounds(image, 1, origin)))

    def test_oversized_ocr_label_does_not_cut_start_of_signature(self):
        image = signature()
        ink = mark_bounds(image, 1, (0, 0))
        for x in range(23, 103, 16):
            cv2.rectangle(image, (x, 123), (x+10, 140), (30, 30, 30), 2)
        # Simulate a tall OCR crop that continued past the field's printed end.
        for n in range(4):
            rotated = np.rot90(image, -n)
            h, w = rotated.shape[:2]
            frame = ScanFrame((0, 0, w, h), n*90)
            label = frame.page_rect(QRectF(22, 115, 110, 35))
            boxes = signature_candidates(rotated, 1, lines=[(label, "签字", n*90)])
            self.assertEqual(len(boxes), 1)
            self.assertTrue(boxes[0].contains(frame.page_rect(ink)))
            self.assertFalse(boxes[0].intersects(frame.page_rect(self.label)))

    def test_existing_text_suppresses_ocr_and_unlabelled_strokes(self):
        engine = Mock()
        boxes = signature_candidates(signature(), 1, lines=[(self.label, "审核日期")], ocr_engine=engine)
        self.assertFalse(boxes)
        engine.recognize.assert_not_called()

    def test_proposal_budget_does_not_discard_previous_results(self):
        image = np.tile(signature()[80:180], (17, 1, 1))
        rows = [(self.label.translated(0, 100*i - 80), "签字") for i in range(17)]
        issues = []
        found = signature_candidates(image, 1, lines=rows[:16], on_issue=issues.append)
        self.assertEqual(len(found), 16)
        self.assertEqual(issues, [])
        self.assertEqual(signature_candidates(image, 1, lines=rows, on_issue=issues.append), found)
        self.assertEqual(len(issues), 1)
        self.assertIn("未完成", issues[0])

    def test_excess_labels_are_reported_even_if_none_have_strokes(self):
        image = blank()
        issues = []
        self.assertFalse(signature_candidates(image, 1, lines=self.native*64, on_issue=issues.append))
        self.assertEqual(issues, [])
        self.assertFalse(signature_candidates(image, 1, lines=self.native*65, on_issue=issues.append))
        self.assertEqual(len(issues), 1)
        self.assertIn("未完成", issues[0])

    def test_one_bounded_read_if_no_cached_lines(self):
        image = cv2.resize(signature(), (1530, 1200))
        engine = Mock()
        scaled_box = np.asarray(self.quad) * 1400 / 510
        engine.recognize.return_value = [OCRResult("签名", scaled_box.tolist(), [], .95, "mock")]
        boxes = signature_candidates(image, 3, ocr_engine=engine)
        self.assertEqual(len(boxes), 1)
        self.assertTrue(boxes[0].contains(mark_bounds(image, 3, (0, 0))))
        engine.recognize.assert_called_once()
        self.assertEqual(max(engine.recognize.call_args.args[0].shape), 1400)

    def test_empty_table_print_and_red_ink_ignored(self):
        table = blank()
        cv2.rectangle(table, (125, 112), (225, 152), (25, 25, 25), 1)
        cv2.line(table, (180, 112), (180, 152), (25, 25, 25), 1)
        printed = blank()
        cv2.putText(printed, "2026", (127, 138), cv2.FONT_HERSHEY_SIMPLEX, .7, (0, 0, 0), 1)
        skewed = cv2.warpAffine(table, cv2.getRotationMatrix2D((175, 132), 1.7, 1),
                                (510, 400), borderValue=(255, 255, 255))
        for image in (blank(), table, skewed, printed, signature((32, 30, 193))):
            self.assertFalse(signature_candidates(image, 1, lines=self.native))

    def test_absent_engine_and_failed_read_are_not_successful_empty_scans(self):
        with self.assertRaises(OCRInspectionError):
            signature_candidates(signature(), 1)
        engine = Mock()
        engine.recognize.return_value = None
        with self.assertRaises(OCRInspectionError):
            signature_candidates(signature(), 1, ocr_engine=engine)
        engine.recognize.side_effect = OCRInspectionError("测试")
        with self.assertRaises(OCRInspectionError):
            signature_candidates(signature(), 1, ocr_engine=engine)
