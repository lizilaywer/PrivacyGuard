# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Review operations with position-scoped persistence and existing PDF undo.

MainWindow contract: doc, page_data, word_doc, word_data, file_path,
active_worker, current_page, _session_store; render_view/render_word_preview,
_capture_undo_state, _set_info_bar_message, btn_save/btn_undo/btn_redo.
New document opens call reset_review(); no worker touches review widgets.
"""
import copy

import fitz
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtWidgets import QDockWidget, QMessageBox

from privacyguard.ui import wrap_review
from privacyguard.ui.panels.redaction_review_panel import RedactionReviewPanel
from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.review_decisions import (page_fingerprint, word_match_key,
                                                 WordReviewStore)


class ReviewMixin:
    def setup_review(self):
        self.review_panel = RedactionReviewPanel(self)
        self.review_dock = QDockWidget("脱敏复核", self)
        self.review_dock.setObjectName("redactionReviewDock")
        self.review_dock.setWidget(self.review_panel)
        from privacyguard.ui.panels.review_list import title_bar
        self.review_dock.setTitleBarWidget(title_bar(self.review_dock, self.review_panel))
        self.review_dock.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.review_dock)
        self.review_dock.hide()
        self.review_panel.wrap_button.clicked.connect(lambda: wrap_review.offer(self))
        from privacyguard.ui.direction_review import open_direction_review
        self.review_panel.direction_button.clicked.connect(lambda: open_direction_review(self))
        self.review_panel.locate.connect(self.review_locate)
        self.review_panel.decide.connect(self.review_decide)
        self.review_panel.inspect_requested.connect(self.start_page_inspection)
        self._review_timer = QTimer(self)
        self._review_timer.setInterval(1000)
        self._review_timer.timeout.connect(self.refresh_review)
        self.review_dock.visibilityChanged.connect(lambda visible: self._review_timer.start() if visible else self._review_timer.stop())
        self.review_dock.visibilityChanged.connect(self._review_layout_changed)
        self.review_dock.topLevelChanged.connect(self._review_layout_changed)
        self.reset_review()

    def reset_review(self):
        self._watermark_terms = None
        self._watermark_hint = ""
        self._word_review_undo = []
        self._word_review_redo = []
        self._word_review_store = None
        self._review_pdf_fingerprints = {}
        self._review_signature = None
        self._inspection_candidates = []
        self._inspection_fingerprint = None
        self._inspection_status = ""
        self._rule_review_cache = (None, [])
        self._rule_review_failed = None
        if hasattr(self, "review_dock"):
            self.review_panel.clear_preview()
            self.review_dock.hide()

    def invalidate_pdf_positions(self):
        """Drop all positions owned by a previous page layout, including hidden panels."""
        self._watermark_hint = ""
        self._inspection_candidates = []
        self._inspection_fingerprint = None
        self._inspection_status = ""
        self._review_pdf_fingerprints = {}
        self._review_signature = None
        self._search_hit_count = 0
        if hasattr(self, "search_results_list"):
            self.search_results_list.clear()
        if hasattr(self, "lbl_search_status"):
            self.lbl_search_status.setText("")
        if hasattr(self, "_search_flash_timer"):
            self._search_flash_timer.stop()
            self._clear_search_flash()
        if hasattr(self, "review_panel"):
            self.review_panel.clear_preview()
            self.review_panel.tree.clear()
            if self.review_dock.isVisible():
                self.refresh_review()

    def _review_position_current(self, row):
        if "page" not in row:
            return self.word_doc is not None
        generation = getattr(self, "_document_generation", 0)
        return (self.doc is not None and row.get("_generation", generation) == generation
                and row["page"] in self.page_data and 0 <= row["page"] < len(self.doc))

    def _review_layout_changed(self, *_args):
        QTimer.singleShot(0, self._refresh_toolbar_responsiveness)
        QTimer.singleShot(60, self._enforce_toolbar_min_width)

    def load_word_review(self):
        self.reset_review()
        self._word_review_store = WordReviewStore(getattr(self, "_word_input_source_path", None) or self.file_path, self._session_store.base_dir)
        for key, decisions in self._word_review_store.load().items():
            if key in self.word_data:
                self.word_data[key]["_review"] = decisions
        self.refresh_word_review_buttons()

    def toggle_review(self):
        self.refresh_review()
        self.review_dock.setVisible(not self.review_dock.isVisible())

    def review_busy(self):
        from privacyguard.utils.scan_state import document_busy
        return document_busy(self)

    def show_pending_review(self):
        """Surface inert candidates after the worker has fully stopped."""
        from privacyguard.utils.review_decisions import scan_notice
        from privacyguard.utils.scan_state import direction_message
        directions = direction_message(self.page_data, warn_only=True)
        if scan_notice(self.page_data) or directions:
            pending = any(entry.get("_pending") for entry in self.page_data.values())
            self.review_panel.filter.setCurrentIndex(4 if pending else 0 if directions else 5)
            self.review_dock.show()
            self.refresh_review()

    def refresh_review(self):
        if not hasattr(self, "review_panel"):
            return
        busy = self.review_busy()
        self.review_panel.tree.setEnabled(not busy)
        self.review_panel.wrap_button.setVisible(self.doc is not None and not busy
                                                 and bool(wrap_review.preview_rows(self.page_data)))
        from privacyguard.utils.scan_state import direction_pages
        directions = direction_pages(self.page_data) if self.doc is not None and not busy else {}
        self.review_panel.direction_button.setVisible(bool(directions))
        if directions:
            uncertain = sum(info["review"] for info in directions.values())
            self.review_panel.direction_button.setText(
                f"查看方向 · {uncertain} 页需核对" if uncertain else f"查看识别方向 · {len(directions)} 页")
        self.review_panel.inspect_button.setEnabled(not busy and self.doc is not None)
        from privacyguard.ui.watermark_ocr import update_button
        update_button(self, busy)
        rows = []
        if self.doc is not None:
            for page, entry in self.page_data.items():
                scanned = page in getattr(self, "_ocr_processed_pages", set())
                rows.append({"page": page, "source": "status", "state": "checked" if scanned else "unchecked",
                             "label": f"第 {page+1} 页 · " + ("检查到待确认项" if entry.get("_pending") else "已扫描" if entry.get("ocr") else "已扫描，零命中") if scanned else f"第 {page+1} 页 · 未扫描/未完成"})
                from privacyguard.utils.review_decisions import pdf_review_rows
                rows.extend(pdf_review_rows(page, entry))
            processed = len(getattr(self, "_ocr_processed_pages", set()))
            pending = sum(row.get("source") == "_pending" for row in rows)
            status = wrap_review.coverage(self.page_data, processed, getattr(self, "_targeted_incomplete", False))
            if pending:
                status += f"还有 {pending} 处待确认，尚未遮罩。"
        elif self.word_doc is not None:
            try:
                rows.extend(self.word_rule_review_rows())
                rule_error = ""
            except RuntimeError:
                rule_error = "\n规则复核未完成，请简化正则后重试。"
            for key, entry in self.word_data.items():
                for source in ("ocr", "manual"):
                    for index, hit in enumerate(entry.get(source, [])):
                        state = entry.get("_review", {}).get(word_match_key(hit), "pending")
                        rows.append({"key": key, "source": source, "index": index, "match_key": word_match_key(hit), "state": state,
                                     "span": [hit.get("start", 0), hit.get("end", 0)],
                                     "label": entry.get("label", key) + " · " + ("自动识别" if source == "ocr" else "手工标记")})
                for key_match, state in entry.get("_review", {}).items():
                    if state == "excluded" and not any(r.get("key") == key and r.get("match_key") == key_match for r in rows):
                        rows.append({"key": key, "match_key": key_match, "source": "ocr", "state": state, "label": entry.get("label", key) + " · 已排除位置"})
            meta = getattr(self, "_word_scan_meta", None) or {}
            status = f'扫描块：{meta.get("scanned_blocks", 0)}/{len(self.word_data)}；' + ("扫描未完成" if meta.get("was_cancelled", True) else "扫描完成")
            status += rule_error
        else:
            status = "打开 PDF 或 Word 后可复核。"
        if busy:
            status += "\n正在扫描，请完成后复核。"
        rows.extend(self._inspection_candidates)
        if self._inspection_status:
            status += "\n" + self._inspection_status
        if self.doc is not None and getattr(self, "_watermark_hint", ""):
            status += "\n" + self._watermark_hint
        if len(rows) > 5000:
            rows.sort(key=lambda r: (r["source"] != "_pending", not r.get("check_bounds")))
            status += f"\n本清单显示前 5000/{len(rows)} 项；其余可在页面复核。"
        if self.doc is not None:
            generation = getattr(self, "_document_generation", 0)
            for row in rows[:5000]:
                row["_generation"] = generation
        signature = repr((rows[:5000], status))
        if signature != self._review_signature:
            self._review_signature = signature
            self.review_panel.set_rows(rows[:5000], status)

    def review_locate(self, row):
        if self.review_busy() or not self._review_position_current(row):
            return
        if row["source"] == "candidate" and not self._inspection_page_current(row):
            return
        if self.doc is not None and "page" in row:
            self.current_page = row["page"]
            if getattr(self, "page_view_mode", False):
                self.set_page_view_mode(False)
            self.render_view()
            if row.get("geometry"):
                self._flash_search_hit(row.get("parts") or row["geometry"])
                if self.review_dock.isVisible():
                    key = (self.current_page, row["choice_key"]) if row.get("needs_preview") else None
                    self.review_panel.preview_parts(self.doc[self.current_page], row.get("parts") or [row["geometry"]],
                                                    row.get("reading_turn", 0), key=key, ink=bool(row.get("ink")))
            self._set_info_bar_message(f'已定位第 {self.current_page+1} 页，请核对选定位置。')
        elif self.word_doc is not None and "key" in row:
            from privacyguard.utils.word_preview_extra import locate_block
            script = locate_block(row["key"], (row.get("span") or [0])[0])
            self.word_preview.page().runJavaScript(script)

    def review_decide(self, row, state):
        if self.review_busy() or not self._review_position_current(row) or state not in ("confirmed", "excluded", "restore"):
            return
        if row["source"] in ("status", "rule"):
            return
        if row.get("needs_preview") and row["source"] == "_pending" and state == "confirmed":
            if getattr(self.review_panel, "preview_key", None) != (row["page"], row["choice_key"]):
                self.review_locate(row)
                self._set_info_bar_message("请先看清原图橙框再确认。无法预览时，请在原页手工框选。")
                return
        if row["source"] == "candidate":
            if not self._inspection_page_current(row):
                return
            if state == "confirmed":
                self.page_data[row["page"]]["manual"].append({"rect": QRectF(*row["geometry"]), "replace_text": ""})
                self._capture_undo_state()
                self.btn_save.setEnabled(True)
                self.render_view()
            if state in ("confirmed", "excluded"):
                self._inspection_candidates.remove(row)
                self.refresh_review()
            return
        if row["source"] == "manual" and state == "confirmed":
            return  # user-created masks already represent an explicit choice
        if row["source"] == "manual" and state == "excluded":
            QMessageBox.information(self, "手工标记", "手工标记请在页面上右键删除；复核清单不会批量撤销手工标记。")
            return
        if state == "excluded":
            if self.word_doc is not None:
                match = self.word_data.get(row.get("key"), {}).get("ocr", [])
                selected = next((hit for hit in match if word_match_key(hit) == row.get("match_key")), None)
                try:
                    rule_rows = self.word_rule_review_rows()
                except RuntimeError:
                    QMessageBox.warning(self, "规则未完成", "请先简化或修正规则，再排除识别结果。")
                    return
                if selected and any(r["key"] == row["key"] and r["span"][0] < selected["end"] and r["span"][1] > selected["start"] for r in rule_rows):
                    QMessageBox.information(self, "此处同时有替换规则", "此处还会被明确的替换规则处理。请先到规则设置中调整，避免排除识别后仍被规则替换。")
                    return
            reply = QMessageBox.question(self, "仅排除此处", "只移除这处自动识别遮罩，其他手工标记或规则仍然有效。确认该识别无需脱敏？",
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                         QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return
        if self.doc is not None:
            entry = self.page_data.get(row["page"])
            if entry is None:
                return
            try:
                fingerprint = page_fingerprint(self.doc[row["page"]])
            except (ValueError, RuntimeError, OSError):
                QMessageBox.warning(self, "未改变复核判断", "无法核对页面内容，请重新打开文档后再复核。")
                return
            from privacyguard.utils.review_decisions import decide_pdf_group
            if not decide_pdf_group(entry, row, state, fingerprint):
                if state == "restore" and row.get("needs_preview"):
                    self._set_info_bar_message("未恢复，请检查此处已有的标记或重新补查。")
                return
            if hasattr(self, "btn_save"):
                self.btn_save.setEnabled(True)
            self._capture_undo_state()
            self.render_view()
            if state == "restore" and row.get("needs_preview"):
                self.show_pending_review()
                self._set_info_bar_message("已恢复到待确认。请核对原图橙框，确认后才遮罩。")
            elif row["source"] == "_pending":
                self._set_info_bar_message(wrap_review.status_text(self.page_data))
        elif self.word_doc is not None:
            entry = self.word_data.get(row.get("key"))
            if entry is None:
                return
            self.capture_word_change()
            if state == "restore":
                entry.setdefault("_review", {}).pop(row["match_key"], None)
                removed = entry.get("_review_removed", {}).pop(row["match_key"], None)
                if removed:
                    entry["ocr"].append(removed)
                else:
                    self._set_info_bar_message("已恢复自动识别资格，请再次智能脱敏以恢复此处遮罩。")
            else:
                entry.setdefault("_review", {})[row["match_key"]] = state
                if state == "excluded":
                    entry.setdefault("_review_removed", {}).update({word_match_key(h): h for h in entry["ocr"] if word_match_key(h) == row["match_key"]})
                    entry["ocr"][:] = [h for h in entry["ocr"] if word_match_key(h) != row["match_key"]]
            self.persist_word_review()
            self.render_word_preview()
            self.refresh_word_review_buttons()
        self.btn_save.setEnabled(True)
        self.refresh_review()

    def persist_word_review(self):
        try:
            if self._word_review_store:
                self._word_review_store.save(self.word_data)
        except (OSError, ValueError, RuntimeError):
            self._set_info_bar_message("复核判断仅保留在本次会话，草稿写入失败。")

    def word_review_undo(self, redo=False):
        source = self._word_review_redo if redo else self._word_review_undo
        target = self._word_review_undo if redo else self._word_review_redo
        if not source or self.review_busy():
            return
        target.append({"data": copy.deepcopy(self.word_data), "meta": copy.deepcopy(getattr(self, "_word_scan_meta", None))})
        snapshot = source.pop()
        self.word_data = snapshot["data"]
        self._word_scan_meta = snapshot["meta"]
        self.persist_word_review()
        self.render_word_preview()
        self.refresh_word_review_buttons()
        self.refresh_review()

    def refresh_word_review_buttons(self):
        self.btn_undo.setEnabled(bool(getattr(self, "_word_review_undo", [])))
        self.btn_redo.setEnabled(bool(getattr(self, "_word_review_redo", [])))

    def word_rule_review_rows(self):
        from privacyguard.utils.helpers_word_rules import build_word_rule_matches
        key = (id(self.word_data), repr(self.word_replace_rules), self.replacement_text)
        if self._rule_review_failed == key:
            raise RuntimeError("Rule review incomplete")
        if self._rule_review_cache[0] != key:
            rows = []
            for block_key, entry in self.word_data.items():
                try:
                    matches = build_word_rule_matches(entry.get("text", ""), self.word_replace_rules, self.replacement_text, soft_breaks=entry.get("_soft_breaks"))
                except RuntimeError:
                    self._rule_review_failed = key
                    raise
                for match in matches:
                    rows.append({"key": block_key, "source": "rule", "state": "confirmed", "span": [match["start"], match["end"]],
                                 "match_key": word_match_key(match), "label": entry.get("label", block_key) + " · 规则替换（规则设置修改）"})
            self._rule_review_cache = key, rows
        return self._rule_review_cache[1]

    def capture_word_change(self):
        self._word_review_undo.append({"data": copy.deepcopy(self.word_data), "meta": copy.deepcopy(getattr(self, "_word_scan_meta", None))})
        del self._word_review_undo[:-20]
        self._word_review_redo.clear()
        self.refresh_word_review_buttons()

    def _inspection_page_current(self, row):
        if row not in self._inspection_candidates or self.doc is None:
            return False
        index = row["page"]
        try:
            self._source_revision.verify()
            if index in self.page_data and 0 <= index < len(self.doc):
                if page_fingerprint(self.doc[index]) == row["fingerprint"]:
                    return True
        except (OSError, ValueError, RuntimeError, fitz.mupdf.FzErrorBase):
            pass
        self._inspection_candidates.remove(row)
        self._set_info_bar_message("原件或页面已变化，请重新打开或补查。")
        self.refresh_review()
        return False

    def start_page_inspection(self):
        if self.doc is None or self.review_busy() or not self._ensure_edit_permission():
            return
        from privacyguard.workers.inspection_worker import InspectionWorker
        try:
            self._source_revision.verify()
            fingerprint = page_fingerprint(self.doc[self.current_page])
            worker = InspectionWorker(self.doc.tobytes(), self.current_page, self)
        except ExportValidationError as error:
            self._set_info_bar_message(str(error))
            return
        except (IndexError, ValueError, RuntimeError, fitz.mupdf.FzErrorBase):
            self._set_info_bar_message("无法创建补查快照，请重试。")
            return
        self._inspection_candidates = []
        self._inspection_fingerprint = fingerprint
        self._inspection_status = "正在补查当前页，只生成候选，不自动遮罩。"
        self.active_worker = worker
        self._refresh_undo_redo_buttons()
        self.active_task_type = "inspection"
        self.btn_scan.setEnabled(False)
        self.btn_cancel_scan.setVisible(True)
        self.btn_cancel_scan.setEnabled(True)
        worker.result.connect(self._receive_inspection)
        worker.failed.connect(self._inspection_failed)
        worker.finished.connect(self._finish_inspection)
        worker.finished.connect(worker.deleteLater)
        from privacyguard.utils.pdf_owner import start_pdf_worker
        start_pdf_worker(worker)
        self.refresh_review()

    def _receive_inspection(self, page, candidates, status):
        if self.sender() is not self.active_worker or self._inspection_fingerprint is None:
            return
        self._inspection_candidates = [dict(c, page=page, source="candidate", state="pending",
                                           label=f'第 {page+1} 页 · 补查{c["kind"]}',
                                           fingerprint=self._inspection_fingerprint) for c in candidates]
        self._inspection_status = status

    def _inspection_failed(self, message):
        if self.sender() is self.active_worker:
            self._inspection_status = message

    def _finish_inspection(self):
        if self.sender() is not self.active_worker:
            return
        self.active_worker = None
        self._refresh_undo_redo_buttons()
        self.active_task_type = None
        self.btn_scan.setEnabled(True)
        self.btn_cancel_scan.hide()
        self.refresh_review()
