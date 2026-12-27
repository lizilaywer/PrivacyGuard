# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Synthetic dense form rows, with no real case text or documents."""

import unittest
from unittest.mock import Mock, patch

import cv2
import fitz
import numpy as np

from privacyguard.ocr.base import OCRResult
from privacyguard.ocr.ink_alignment import ink_sub_rect
from privacyguard.ocr.line_wrap import WrapMatcher
from privacyguard.ocr.mixed_pdf import iter_ocr_records
from privacyguard.ocr.rapidocr import RapidOCREngine
from privacyguard.ocr.scan_lines import MeasuredBox, recover_rows, selection_text
from privacyguard.ocr.wrapped_search import cached_wraps, line_part
from privacyguard.utils.literal_keywords import compile_keyword_patterns
from privacyguard.workers.ocr_worker import OCRWorker
from privacyguard.workers.search_worker import DocSearchWorker

UPPER = "核对文件请按顺序提"
LOWER = "交报告后再行确认"
OTHER = "仍需提交正确文件"
EXTRA = "注意提示勿重复填"
WORDS = [UPPER, LOWER, OTHER, EXTRA]


def form(rows=WORDS, pitch=14, *, width=148):
    # Synthetic strokes with a 2px leading gap between lines. The detector
    # pads each line by 5px on both sides, producing overlapping rectangles.
    image = np.full((24 + pitch * len(rows), width, 3), 255, np.uint8)
    items = []
    for i, word in enumerate(rows):
        y = 12 + pitch * i
        for j in range(len(word)):
            x = 16 + 14 * j
            image[y : y + 12, x : x + 11 : 4] = 30
            image[y + 4 : y + 6, x : x + 11] = 30
        left, right = 13, 16 + 14 * len(word)
        box = [[left, y - 5], [right, y - 5], [right, y + 17], [left, y + 17]]
        items.append(OCRResult(word, box, [], 0.97, "rapidocr"))
    return image, items


class DenseLinesTest(unittest.TestCase):
    def setUp(self):
        self.image, self.records = form()
        self.engine = Mock()
        self.engine.recognize_lines.return_value = [(LOWER, 0.99)]
        self.patterns = compile_keyword_patterns(["提交"])
        self.matcher = WrapMatcher(self.patterns)

    def repair(self, rows, **kwargs):
        return recover_rows(self.image, rows, self.engine, lambda: False, patterns=self.patterns, **kwargs)

    def pairs(self, rows, separators=()):
        return self.matcher.image(
            list(iter_ocr_records(rows)), (0, 0, 148, 80), 1, line_part, dividers=separators
        )

    def test_selection_joins_only_neighbouring_han_on_one_row(self):
        def part(text, x, y):
            return OCRResult(
                text, [[x, y], [x + 50, y], [x + 50, y + 40], [x, y + 40]], [], 0.98, "rapidocr"
            )

        first = part("提", 0, 2)
        self.assertEqual(selection_text([part("交", 40, 0), first]), "提交")
        self.assertEqual(selection_text([first, part("交", 0, 45)]), "提\n交")
        self.assertEqual(selection_text([first, part("交", 90, 2)]), "提\n交")
        self.assertEqual(selection_text([first, part("交", 1, 2)]), "提\n交")
        self.assertEqual(selection_text([first, part("A", 40, 2)]), "提\nA")
        self.assertEqual(selection_text([]), "")

    def test_manual_region_worker_shows_one_phrase(self):
        from main import _RegionOCRWorker

        self.engine.is_available.return_value = True
        self.engine.recognize.return_value = [
            OCRResult("提", [[0, 0], [50, 0], [50, 39], [0, 39]], [], 0.99, "rapidocr"),
            OCRResult("交", [[40, 0], [83, 0], [83, 39], [40, 39]], [], 0.99, "rapidocr"),
        ]
        with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=self.engine):
            worker = _RegionOCRWorker(self.image)
            readings = []
            worker.finished_ok.connect(readings.append)
            worker.run()
            self.assertEqual(readings, ["提交"])

    def test_padding_is_not_line_spacing(self):
        self.assertFalse(self.pairs(self.records))
        fixed = self.repair(self.records)
        self.engine.recognize_lines.assert_not_called()
        self.assertIsInstance(fixed[0].box, MeasuredBox)
        self.assertNotIsInstance(self.records[0].box, MeasuredBox)
        (match,) = self.pairs(fixed)
        first, second = match.parts
        self.assertTrue(first.x0 > 100 and second.x1 < 32)
        self.assertLess(first.y1, second.y0)
        masks = match.masks({"提交": "甲"})
        self.assertEqual({m["status"] for m in masks}, {"suggested"})
        self.assertEqual(len({m["group"] for m in masks}), 1)
        self.assertEqual(sum(m["replace_text"] == "甲" for m in masks), 1)

    def test_missing_second_line_reuses_recognizer(self):
        fixed = self.repair(self.records[:1] + self.records[2:])
        self.engine.recognize_lines.assert_called_once()
        self.assertEqual(len(self.engine.recognize_lines.call_args.args[0]), 1)
        self.assertEqual([m.term for m in self.pairs(fixed)], ["提交"])
        self.assertEqual(sum(r.text.count("提交") for r in fixed), 1)

    def test_missing_first_line_and_two_full_rows(self):
        self.engine.recognize_lines.return_value = [(UPPER, 0.98), (OTHER, 0.99)]
        fixed = self.repair(self.records[1::2])
        self.assertEqual([m.term for m in self.pairs(fixed)], ["提交"])
        self.assertEqual(sum(r.text.count("提交") for r in fixed), 1)

    def test_never_join_across_grid_or_other_regions(self):
        fixed = self.repair(self.records)
        self.assertFalse(self.pairs(fixed, ((25, 0, 148),)))
        self.image[:, 70:72] = 0
        self.assertIs(self.repair(self.records), self.records)
        self.engine.recognize_lines.assert_not_called()
        clip = (0, 0, 148, 80)
        cache = {
            "text": UPPER + "\n" + LOWER,
            "regions": [(clip, ()), ((1, 0, 148, 80), ())],
            "spans": [(0, 9, (16, 12, 123, 12)), (10, 18, (16, 26, 109, 12))],
        }
        self.assertFalse(cached_wraps(self.matcher, cache))

    def test_no_crossing_columns_or_filling_sparse_page(self):
        self.image[:, 51:84] = 255
        self.assertIs(self.repair(self.records), self.records)
        self.image, records = form(pitch=27)
        self.assertIs(self.repair(records), records)
        self.engine.recognize_lines.assert_not_called()

    def test_weak_or_malformed_rows_do_not_invent_hits(self):
        for item in [(LOWER, 0.45), ("交□告后再行确认", 0.999), ("交", 0.95)]:
            self.engine.recognize_lines.return_value = [item]
            fixed = self.repair(self.records[:1] + self.records[2:])
            self.assertFalse(self.pairs(fixed))
        self.engine.recognize_lines.return_value = []
        with self.assertRaises(ValueError):
            self.repair(self.records[:1] + self.records[2:])

    def test_cancelled_or_unsupported_engine(self):
        for stop, engine in [(True, self.engine), (False, object())]:
            self.assertIs(recover_rows(self.image, self.records, engine, lambda: stop), self.records)
        self.engine.recognize_lines.assert_not_called()

    def test_enhanced_and_original_do_not_duplicate_or_drop_keyword(self):
        self.engine.recognize_lines.return_value = [(s, 0.999) for s in WORDS]
        self.records[2].text = "仍需提交正确文本"
        fixed = self.repair(self.records, enhanced=True)
        self.assertEqual(sum(r.text.count("提交") for r in fixed), 1)
        self.assertEqual(len(self.pairs(fixed)), 1)
        self.engine.recognize_lines.return_value[2] = ("仍需提供正确文本", 0.999)
        self.assertTrue(any("提交" in r.text for r in self.repair(self.records, enhanced=True)))

    def test_lower_score_cannot_duplicate_a_full_row(self):
        answers = [(s, 0.99) for s in WORDS]
        answers[2] = ("仍需提交正确文本", 0.91)
        self.engine.recognize_lines.return_value = answers
        fixed = self.repair(self.records, enhanced=True)
        self.assertEqual(len(fixed), 4)
        self.assertEqual([r.text for r in fixed if "提交" in r.text], [OTHER])

    def test_fragment_at_other_end_cannot_be_absorbed_by_spurious_match(self):
        # A different occurrence of the same string must never move a mask.
        self.records[2].text = "提交"
        self.records[2].box = [[100, 40], [125, 40], [125, 52], [100, 52]]
        self.engine.recognize_lines.return_value = [("提交文件仔细核对", 0.999)]
        fixed = self.repair(self.records)
        self.assertEqual([r for r in fixed if "提交" in r.text], [self.records[2]])

    def test_cancellation_discards_partial_recognition(self):
        stop = Mock(side_effect=[False, False, True])
        with self.assertRaises(InterruptedError):
            recover_rows(self.image, self.records[:1] + self.records[2:], self.engine, stop)
        self.assertNotIsInstance(self.records[0].box, MeasuredBox)

    def test_over_budget_does_not_start_a_recognition_job(self):
        image, rows = form(WORDS * 18)
        with self.assertRaises(ValueError):
            recover_rows(image, rows[:1], self.engine, lambda: False)
        self.engine.recognize_lines.assert_not_called()

    def test_ink_stays_in_row_with_light_edge(self):
        self.image[27:34, 14:16] = 189
        row = self.repair(self.records)[1]
        (x, y, w, h), _ = ink_sub_rect(row.box, row.text, (0, 1), self.image, 1)
        self.assertLessEqual(x, 14)
        self.assertLessEqual(x + w, 30)
        self.assertTrue(24 <= y <= 26 and 38 <= y + h <= 40)

    def test_integration_search_cache_and_scan_share_repaired_layout(self):
        png = cv2.imencode(".png", self.image)[1].tobytes()
        with fitz.open() as doc:
            page = doc.new_page(width=74, height=40)
            page.insert_image(page.rect, stream=png)
            buf = doc.tobytes()
        self.engine.is_available.return_value = True
        self.engine.recognize.return_value = self.records[:1] + self.records[2:]
        cache = {}
        with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=self.engine):
            for _ in range(2):
                search = DocSearchWorker(buf, "提交", cache)
                done, hits = [], []
                search.hit_signal.connect(lambda *args: hits.append(args[-1]))
                search.finished_signal.connect(done.append)
                search.run()
                self.assertEqual(done, [2])
                self.assertEqual(sorted(len(hit) for hit in hits), [2, 4])
            self.assertEqual(self.engine.recognize_lines.call_count, 1)
            for targeted in (True, False):
                scan = OCRWorker(
                    "",
                    [],
                    False,
                    "",
                    2,
                    0,
                    0,
                    pdf_bytes=buf,
                    custom_keyword_rules=[{"find": "提交", "replace": "甲"}],
                    rule_name_pairs=[("全文查找", ".")] if targeted else [],
                )
                results = []
                scan.page_result_signal.connect(lambda _, records: results.extend(records))
                scan.run()
                self.assertEqual(len(results), 3)
                self.assertEqual(sum(hit.get("status") == "suggested" for hit in results), 2)
                self.assertEqual(sum(hit.get("replace_text") == "甲" for hit in results), 2)

    def _wrapped_worker_case(self, words, *, phone=False, barrier=False, width=148):
        """One-sided realignment must not remove a previously viable line pair."""
        image, records = form(words, pitch=17, width=width)
        for i, row in enumerate(records):
            top = 10 + 17*i
            right = 16 + 14*len(row.text)
            row.box = [[14, top], [right, top], [right, top+16], [14, top+16]]
        if barrier:
            image[42, :] = 0
        with fitz.open() as doc:
            page = doc.new_page(width=image.shape[1]/2, height=image.shape[0]/2)
            page.insert_image(page.rect, stream=cv2.imencode(".png", image)[1].tobytes())
            buf = doc.tobytes()
        self.engine.is_available.return_value = True
        self.engine.recognize.return_value = records
        self.engine.recognize_lines.side_effect = lambda crops: [("", .1)] * len(crops)
        rules = [r"(?<!\d)(1[3-9]\d{9})(?!\d)"] if phone else []
        scans = []
        searches = []
        with patch("privacyguard.ocr.rapidocr.RapidOCREngine", return_value=self.engine):
            for targeted in (False, True):
                worker = OCRWorker(
                    "", rules, False, "", 2, 0, 0, pdf_bytes=buf,
                    custom_keyword_rules=[] if phone and not targeted else [{"find": "提交", "replace": "甲"}],
                    rule_name_pairs=[("全文查找", ".")] if targeted and not phone else [],
                )
                hits, failures = [], []
                worker.page_result_signal.connect(lambda _, data: hits.extend(data))
                worker.error_signal.connect(failures.append)
                worker.page_issue_signal.connect(lambda _, messages: failures.extend(messages))
                worker.run()
                self.assertEqual(failures, [])
                scans.append(hits)
            cache = {}
            self.engine.recognize.reset_mock()
            for _ in range(2):
                search = DocSearchWorker(buf, "提交", cache)
                found = []
                search.hit_signal.connect(lambda *args: found.append(args[-1]))
                search.error_signal.connect(failures.append)
                search.run()
                self.assertEqual(failures, [])
                searches.append(found)
            self.assertEqual(self.engine.recognize.call_count, 1)
            self.assertEqual(searches[0], searches[1])
        return scans, searches[0]

    def test_uneven_right_edge_needs_explicit_confirmation(self):
        # A longer heading three cells past a regular block of aligned rows.
        # Keep both OCR entrances and the shared search cache on the same pair.
        lines = ["办理人应仔细阅读出示文件要求", "申请人应持原件到窗口登记",
                 "工作人员将出具收件回执", "如有异议可以申请办理提",
                 "交手续并补充其他证明材料", "请在规定期限内联系服务窗口"]
        scans, found = self._wrapped_worker_case(lines, width=240)
        for hits in scans:
            self.assertEqual(len(hits), 2)
            self.assertEqual({h["status"] for h in hits}, {"suggested"})
            self.assertTrue(all("可能跨段" in h["review_hint"] for h in hits))
            self.assertEqual(sum(h["replace_text"] == "甲" for h in hits), 1)
            self.assertEqual(len({h["group"] for h in hits}), 1)
        self.assertEqual([len(parts) for parts in found], [2])

    def test_ragged_ocr_does_not_skip_a_barrier_or_short_heading(self):
        from privacyguard.ocr.line_wrap import Row

        def match(heading="如有异议可以申请办理提", *, divider=False, blocked=False,
                  suffix=False, shift=0, source="ocr", last="交材料", refs=True):
            lines = ["办理人应仔细阅读出示文件要求", heading, last]
            if refs:
                lines += ["工作人员将出具收件回执", "请在规定期限内联系服务窗口"]
            rows = []
            for i, text in enumerate(lines):
                x, y = 10 + (shift if i == 2 else 0), 10 + 16 * i
                rows.append(Row(text, fitz.Rect(x, y, x + 12 * len(text), y + 12), 12, index=i))
            if suffix:
                rows.append(Row("示", fitz.Rect(152, 26, 164, 38), 12, index=len(rows)))
            return list(self.matcher.match(
                rows, 210, fitz.Rect(0, 0, 210, 120), line_part, source=source,
                dividers=lambda: [(40, 0, 210)] if divider else (), blocked=lambda a, b: blocked))

        self.assertEqual(len(match()), 1)
        self.assertEqual(len(match(last="交")), 1)
        for case in (dict(heading="摘要提"), dict(divider=True), dict(blocked=True),
                     dict(suffix=True), dict(shift=40), dict(source="text"), dict(refs=False),
                     dict(last="，交材料"), dict(heading="如有异议可以申请办理提。")):
            with self.subTest(case=case):
                self.assertFalse(match(**case))

    def test_original_single_character_wrap_survives_one_sided_alignment(self):
        scans, found = self._wrapped_worker_case([EXTRA, UPPER, "交", EXTRA])
        for hits in scans:
            self.assertEqual(len(hits), 2)
            self.assertEqual({h["status"] for h in hits}, {"suggested"})
            self.assertEqual(sum(h["replace_text"] == "甲" for h in hits), 1)
            self.assertEqual(len({h["group"] for h in hits}), 1)
        self.assertEqual([len(parts) for parts in found], [2])

    def test_original_layout_cannot_bypass_divider(self):
        scans, found = self._wrapped_worker_case([EXTRA, UPPER, "交", EXTRA], barrier=True)
        self.assertEqual(scans, [[], []])
        self.assertEqual(found, [])

    def test_unrelated_keyword_does_not_remove_phone_proposal(self):
        (preset, combined), _ = self._wrapped_worker_case(
            ["联系电话如下138", "00000000", EXTRA], phone=True
        )
        self.assertEqual(len(preset), 2)
        self.assertEqual({h["rule"] for h in preset}, {"手机号码"})
        self.assertEqual(combined, preset)

    def test_overlapping_layouts_keep_only_measured_location(self):
        scans, found = self._wrapped_worker_case([UPPER, LOWER, EXTRA])
        for hits in scans:
            self.assertEqual(len(hits), 2)
            self.assertEqual(sum(h["replace_text"] == "甲" for h in hits), 1)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0][3], 6)
        self.assertEqual(found[0][1][3], 6)

    def test_recognizer_uses_existing_instance_without_switching_detector(self):
        engine = RapidOCREngine()
        raw = Mock(use_det=True, use_cls=True)
        engine._engine = raw
        raw.recognize_txt.return_value = Mock(txts=[UPPER], scores=[0.99])
        self.assertEqual(engine.recognize_lines([self.image]), [(UPPER, 0.99)])
        raw.recognize_txt.assert_called_once()
        self.assertTrue(raw.use_det and raw.use_cls)
        raw.assert_not_called()
