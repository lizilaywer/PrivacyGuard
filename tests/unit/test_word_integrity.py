# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""End-to-end Word source positions, selection guards and batch outcomes."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from docx import Document
from docx.enum.text import WD_BREAK
from PIL import Image

from privacyguard.ui.word_bridge import WebViewBridge
from privacyguard.utils.export_transaction import ExportValidationError, save_verified_docx
from privacyguard.utils.helpers_ui import build_batch_result_rows
from privacyguard.utils.helpers_word_rules import batch_status_notes, build_word_rule_matches
from privacyguard.utils.rule_templates import canonical_file
from privacyguard.utils.word_layout import bind_preview, panel_marks, preview_html
from privacyguard.utils.word_parts import build_word_data, apply_word_data, apply_word_rules
from privacyguard.utils.word_wrap import exact_spans, search_word
from privacyguard.workers.batch_replace_worker import WordBatchReplaceWorker
from privacyguard.workers.word_worker import WordWorker

TERM = "刘德华"
RULE = {"enabled": True, "mode": "exact", "find": TERM, "replace": "甲"}
TOKEN = "pg_test_"


def picture(paragraph):
    data = BytesIO()
    Image.new("RGB", (21, 25), (80, 50, 40)).save(data, format="PNG")
    data.seek(0)
    paragraph.add_run().add_picture(data)
    return data.getvalue()


def window(doc):
    return SimpleNamespace(
        word_data=build_word_data(doc),
        doc_type="docx",
        active_worker=None,
        _word_layout_id=TOKEN,
        render_word_preview=Mock(),
        refresh_review=Mock(),
        capture_word_change=Mock(),
        replacement_text="甲",
        btn_save=Mock(),
        _set_info_bar_message=Mock(),
    )


def layout(doc, receive=lambda image: {}):
    entries = build_word_data(doc)
    html = preview_html(doc, entries, TOKEN, receive)
    return BeautifulSoup(bind_preview("<body>" + html + "</body>", entries, TOKEN), "html.parser")


class TestWordLayout(TestCase):
    def test_body_and_table_and_nested_table_and_repeated_cell_text(self):
        for body_first in (False, True):
            doc = Document()
            if body_first:
                doc.add_paragraph(TERM)
            cell = doc.add_table(1, 1).cell(0, 0)
            cell.text = TERM
            cell.add_paragraph(TERM)
            cell.add_table(1, 1).cell(0, 0).text = TERM
            if not body_first:
                doc.add_paragraph(TERM)
            original = doc.part.blob
            soup = layout(doc)
            self.assertEqual(doc.part.blob, original)
            self.assertEqual(soup.select_one("body > p")["data-key"], "paragraph_0")
            outer = soup.select("body > table > tr > td > p")
            self.assertEqual(
                [(v["data-key"], v["data-start"]) for v in outer if v.text],
                [("table_0_cell_0_0", "0"), ("table_0_cell_0_0", "4")],
            )
            self.assertTrue(soup.select_one("table table p")["data-key"].startswith("xml:"))
            w = window(doc)
            self.assertTrue(WebViewBridge(w).add_manual_redaction(TOKEN, "table_0_cell_0_0", 4, 7, TERM))
            apply_word_data(doc, w.word_data, [], "甲")
            self.assertEqual(doc.paragraphs[0].text, TERM)
            self.assertEqual(cell.paragraphs[0].text, TERM)
            self.assertEqual(cell.paragraphs[1].text, "甲")
            self.assertEqual(cell.tables[0].cell(0, 0).text, TERM)

    def test_failed_or_stale_scan_never_drops_previous_marks(self):
        from copy import deepcopy
        from privacyguard.utils.scan_state import word_snapshot

        previous = {"paragraph_0": {"text": TERM, "ocr": [], "manual": [{"start": 0, "end": 3}]}}
        incomplete = {"__scan_meta__": {"error_type": "MemoryError"}}
        for results in (
            incomplete,
            {},
            None,
            {"paragraph_0": dict(previous["paragraph_0"], manual=[]), "__scan_meta__": {"processed_items": 1}},
        ):
            restored, meta = word_snapshot(previous, results)
            self.assertIs(restored, previous)
            self.assertTrue(meta["error_type"])
            self.assertEqual(meta["processed_items"], 0)
        scanned = deepcopy(previous)
        scanned["paragraph_0"]["ocr"] = [{"start": 0, "end": 3}]
        restored, meta = word_snapshot(previous, dict(scanned, __scan_meta__={"processed_items": 1}))
        self.assertEqual(restored, scanned)
        self.assertEqual(meta["processed_items"], 1)

    def test_manual_edits_wait_for_queued_results_after_the_thread_stops(self):
        doc = Document()
        doc.add_paragraph(TERM)
        w = window(doc)
        w.active_worker = SimpleNamespace(isRunning=lambda: False)
        with patch("privacyguard.ui.word_bridge.QMessageBox.information"):
            self.assertFalse(WebViewBridge(w).add_manual_redaction(TOKEN, "paragraph_0", 0, 3, TERM))
        w.capture_word_change.assert_not_called()

    def test_unknown_anchor_fails_closed_and_offers_supplemental_block(self):
        doc = Document()
        doc.add_paragraph(TERM)
        blocks = build_word_data(doc)
        for value in (
            '<p data-key="forged">刘德华</p>',
            '<p><a id="pg_test_0"></a>陈某</p>',
            '<p><a id="pg_test_0"></a>刘德华</p>' * 2,
        ):
            soup = BeautifulSoup(bind_preview("<body>" + value + "</body>", blocks, TOKEN), "html.parser")
            self.assertFalse(soup.select("body > p[data-key]"))
            self.assertEqual(soup.select_one('details p[data-key="paragraph_0"]').text, TERM)

    def test_layout_uses_only_local_picture_and_original_is_untouched(self):
        doc = Document()
        p = doc.add_paragraph("前")
        image = picture(p)
        p.add_run(TERM)
        p.add_run("后")
        seen = []

        def receive(value):
            with value.open() as stream:
                seen.append(stream.read())
            return {"src": "foo.png"}

        soup = layout(doc, receive)
        self.assertEqual(seen, [image])
        self.assertEqual(soup.select_one('p[data-key="paragraph_0"] img')["src"], "foo.png")
        notes = {}
        data = build_word_data(doc, risks=notes)
        self.assertEqual(sum(notes.values()), 1)
        self.assertEqual(notes, apply_word_data(doc, data, [RULE], "甲"))
        self.assertEqual(p.text, "前甲后")
        self.assertEqual(len(doc.inline_shapes), 1)

    def test_rejects_stale_wrong_and_out_of_bounds_unicode_selections(self):
        doc = Document()
        p = doc.add_paragraph("𠮷😀" + TERM + " " + TERM)
        w = window(doc)
        bridge = WebViewBridge(w)
        key = "paragraph_0"
        with patch("privacyguard.ui.word_bridge.QMessageBox.warning") as warn:
            self.assertFalse(bridge.add_manual_redaction("other", key, 2, 5, TERM))
            self.assertFalse(bridge.add_manual_redaction(TOKEN, key, 4, 7, TERM))
            self.assertFalse(bridge.add_manual_redaction(TOKEN, key, 6, 10, TERM))
            self.assertFalse(bridge.add_manual_redaction_global(TOKEN, key, 1, 4, TERM))
            self.assertEqual(warn.call_count, 3)
        w.capture_word_change.assert_not_called()
        self.assertTrue(bridge.add_manual_redaction(TOKEN, key, 6, 9, TERM))
        apply_word_data(doc, w.word_data, [], "甲")
        self.assertEqual(p.text, "𠮷😀刘德华 甲")

    def test_changed_location_same_text_is_rejected(self):
        doc = Document()
        doc.add_paragraph(TERM)
        data = build_word_data(doc)
        data["paragraph_0"]["_positions"] = [(999, 0, 3)]
        with self.assertRaises(ExportValidationError):
            apply_word_data(doc, data, [RULE], "甲")

    def test_same_word_multiple_formats_and_soft_break_single_replacement(self):
        doc = Document()
        p = doc.add_paragraph()
        p.add_run("刘").bold = True
        p.add_run("德\n")
        p.add_run("华").italic = True
        doc.add_paragraph(TERM)
        w = window(doc)
        key = "paragraph_0"
        entry = w.word_data[key]
        self.assertEqual(entry["_soft_breaks"], [2])
        self.assertEqual(len(search_word(entry, TERM)), 1)
        self.assertEqual(len(search_word(entry, TERM, True)), 1)
        bridge = WebViewBridge(w)
        self.assertTrue(bridge.add_manual_redaction_global(TOKEN, key, 0, 4, p.text))
        self.assertEqual(len(w.word_data["paragraph_1"]["manual"]), 1)
        self.assertTrue(bridge.remove_manual_redaction(TOKEN, key, 0, 4))
        self.assertFalse(any(e["manual"] for e in w.word_data.values()))
        matches = build_word_rule_matches(p.text, [RULE], soft_breaks=[2])
        self.assertEqual(matches[0]["text"], p.text)
        self.assertNotIn("text", panel_marks(matches, True)[0])
        self.assertEqual(apply_word_rules(doc, [RULE], "甲")["total_replacements"], 2)
        self.assertEqual(p.text, "甲\n")
        self.assertEqual(len(p.runs), 3)
        self.assertTrue(p.runs[0].bold)
        self.assertTrue(p.runs[2].italic)

    def test_scanner_maps_wrapped_keyword_back_to_original_text(self):
        doc = Document()
        p = doc.add_paragraph("委托人刘德\n华。")
        data = build_word_data(doc)
        worker = WordWorker(doc, data, [], "", "乙", custom_keyword_rules=[RULE])
        result = []
        worker.finished_signal.connect(result.append)
        worker.run()
        hits = result[0]["paragraph_0"]["ocr"]
        self.assertEqual([(h["start"], h["end"], h["text"]) for h in hits], [(3, 7, "刘德\n华")])
        apply_word_data(doc, result[0], [], "乙", [RULE])
        self.assertEqual(p.text, "委托人甲\n。")

    def test_page_column_empty_lines_and_cell_paragraphs_are_not_joined(self):
        doc = Document()
        for kind in (WD_BREAK.PAGE, WD_BREAK.COLUMN):
            p = doc.add_paragraph("刘德")
            p.runs[-1].add_break(kind)
            p.add_run("华")
        doc.add_paragraph("刘德\n\n华")
        doc.add_paragraph("刘德\t华")
        cell = doc.add_table(1, 1).cell(0, 0)
        cell.text = "刘德"
        cell.add_paragraph("华")
        for entry in build_word_data(doc).values():
            self.assertFalse(search_word(entry, TERM))
        self.assertEqual(apply_word_rules(doc, [RULE], "甲")["total_replacements"], 0)
        self.assertEqual(list(exact_spans("aaa", "aa")), [(0, 2), (1, 3)])

    def test_conflicts_reported_once_per_union_without_original_words(self):
        from privacyguard.utils.word_parts import WORD_CONFLICT

        for mode in ("rules", "keywords"):
            doc = Document()
            p = doc.add_paragraph("原告刘德\n华，刘德华。")
            rules = [RULE, dict(RULE, find="刘德", replace="乙")]
            data = build_word_data(doc)
            worker = WordWorker(doc, data, [], "", "乙", custom_keyword_rules=rules if mode == "keywords" else [])
            output = []
            worker.finished_signal.connect(output.append)
            worker.run()
            notes = apply_word_data(doc, output[0], [] if mode == "keywords" else rules, "乙", rules)
            self.assertEqual(notes[WORD_CONFLICT], 2, (mode, notes))
            self.assertNotIn(TERM, str(notes))
            self.assertEqual(p.text, "原告甲\n，甲。")

    def test_same_label_no_unnecessary_alert_and_adjacent_words_stay_separate(self):
        doc = Document()
        p = doc.add_paragraph(TERM + TERM)
        rules = [RULE, dict(RULE, find="刘德")]
        notes = apply_word_data(doc, build_word_data(doc), rules, "乙")
        self.assertFalse(notes)
        self.assertEqual(p.text, "甲甲")

    def test_batch_rule_conflicts_keep_output_out_of_unqualified_success(self):
        for with_image in (False, True):
            with TemporaryDirectory() as directory:
                doc = Document()
                p = doc.add_paragraph("原告刘德\n华。")
                if with_image:
                    picture(p)
                path = Path(directory) / "test.docx"
                doc.save(path)
                before = path.read_bytes()
                worker = WordBatchReplaceWorker([str(path)], [RULE, dict(RULE, find="华", replace="乙")], "甲")
                results = []
                worker.finished_signal.connect(results.append)
                worker.file_error_signal.connect(lambda *args: worker.provide_error_decision("stop"))
                worker.run()
                result = results[0]
                self.assertFalse(result["failed"] or result["success"])
                (record,) = result["needs_review"]
                self.assertEqual((record["conflicts"], record["images"]), (1, int(with_image)))
                self.assertIn("规则待核对", record["output"])
                self.assertEqual(Document(record["output"]).paragraphs[0].text, "原告甲\n。")
                self.assertEqual(before, path.read_bytes())
                (row,) = build_batch_result_rows(result)
                for message in (row["detail"], "".join(batch_status_notes(result))):
                    self.assertIn("规则重叠", message)
                    self.assertNotIn(TERM, message)
                    self.assertEqual("图片" in message, with_image)

    def test_batch_plan_outcomes_and_output_content(self):
        with TemporaryDirectory() as directory:
            paths = []
            for index in range(6):
                doc = Document()
                p = doc.add_paragraph("刘德\n华" if index != 4 else "未命中")
                if index == 5:
                    picture(p)
                path = Path(directory) / f"file{index}.docx"
                doc.save(path)
                paths.append(str(path))
            mapping = {
                canonical_file(p): rules
                for p, rules in zip(paths, [[], [dict(RULE, enabled=False)], None, [RULE], [RULE], [RULE]])
            }
            worker = WordBatchReplaceWorker(paths, [], "甲", file_plan=mapping)
            results = []
            worker.finished_signal.connect(results.append)
            worker.file_error_signal.connect(lambda *args: worker.provide_error_decision("stop"))
            worker.run()
            result = results[0]
            self.assertEqual(result["failed"], [])
            self.assertEqual(result["unconfigured"], paths[:2])
            self.assertEqual(result["skipped"], [paths[2]])
            self.assertEqual([e["total_replacements"] for e in result["success"]], [1, 0])
            self.assertEqual(result["needs_review"][0]["images"], 1)
            self.assertEqual(result["processed"], 6)
            self.assertEqual(len(build_batch_result_rows(result)), 6)
            self.assertEqual(len(list(Path(directory).glob("*__*.docx"))), 3)
            self.assertIn("规则未命中", "".join(batch_status_notes(result)))
            self.assertIn("图片待核对", result["needs_review"][0]["output"])
            self.assertEqual(Document(result["success"][0]["output"]).paragraphs[0].text, "甲\n")
            self.assertEqual(Document(paths[3]).paragraphs[0].text, "刘德\n华")

    def test_automatic_batch_filename_race_does_not_clobber_existing_document(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "already.docx"
            target.write_bytes(b"existing")
            with self.assertRaises(ExportValidationError):
                save_verified_docx(Document(), target, new_file=True)
            self.assertEqual(target.read_bytes(), b"existing")
