# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Validated bridge between the original Word preview and its XML blocks."""

from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtWidgets import QMessageBox

from privacyguard.utils.word_wrap import exact_spans, projection


class WebViewBridge(QObject):
    """Require the document session, source block, offsets and text to agree."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._scroll_position = 0
        self._pending_scroll_restore = False

    @pyqtSlot(str)
    def preview_loaded(self, url):
        for loader in self.main_window._word_loads.values():
            loader.dom_loaded(url)

    def _entry(self, session, key):
        w = self.main_window
        if not session or session != getattr(w, "_word_layout_id", None) or w.doc_type != "docx":
            return None
        # W4: a scan completes by replacing the entire data snapshot.
        from privacyguard.utils.scan_state import document_busy

        if document_busy(w):
            QMessageBox.information(w, "正在处理文档", "请等待任务结束后再修改手动脱敏。")
            return None
        return w.word_data.get(key)

    def _selection(self, session, key, start, end, text):
        entry = self._entry(session, key)
        if entry is None:
            return None
        original = entry["text"]
        if not (0 <= start < end <= len(original) and text.strip() and original[start:end] == text):
            QMessageBox.warning(self.main_window, "未添加脱敏", "选区和原文位置没有对上，请在左侧同一段内重新选择。")
            return None
        return entry

    def _finish(self):
        w = self.main_window
        w.render_word_preview()
        w.refresh_review()
        w.btn_save.setEnabled(True)
        return True

    @pyqtSlot(str, str, int, int, str, result=bool)
    def add_manual_redaction(self, session, key, start, end, text):
        entry = self._selection(session, key, start, end, text)
        if entry is None:
            return False
        if any(start < old["end"] and old["start"] < end for old in entry["manual"]):
            QMessageBox.warning(self.main_window, "未添加脱敏", "与手动脱敏范围重叠，请先撤销原有标记再选择。")
            return False
        w = self.main_window
        w.capture_word_change()
        entry["manual"].append(dict(start=start, end=end, text=text, replacement=w.replacement_text, mode="exact"))
        return self._finish()

    @pyqtSlot(str, str, int, int, str, result=bool)
    def add_manual_redaction_global(self, session, key, start, end, text):
        entry = self._selection(session, key, start, end, text)
        if entry is None:
            return False
        w = self.main_window
        joined = projection(entry["text"], entry.get("_soft_breaks"))
        term = text
        if joined and "\n" in text:
            term = "".join(entry["text"][i] for i in joined.offsets if start <= i < end)
        additions = []
        for data in w.word_data.values():
            source = data["text"]
            for left, right in exact_spans(source, term, data.get("_soft_breaks")):
                if any(old["start"] <= left and right <= old["end"] for old in data["manual"]):
                    continue
                additions.append(
                    (
                        data,
                        dict(
                            start=left,
                            end=right,
                            text=source[left:right],
                            term=term,
                            replacement=w.replacement_text,
                            mode="global",
                        ),
                    )
                )
        if not additions:
            w._set_info_bar_message("这些位置已标记，无需重复添加。")
            return False
        w.capture_word_change()
        for data, match in additions:
            data["manual"].append(match)
        return self._finish()

    @pyqtSlot(str, str, int, int, result=bool)
    def remove_manual_redaction(self, session, key, start, end):
        entry = self._entry(session, key)
        if entry is None:
            return False
        w = self.main_window
        for item in entry["manual"]:
            if (item["start"], item["end"]) != (start, end):
                continue
            w.capture_word_change()
            if item.get("mode") == "global":
                term = item.get("term", item["text"])
                for data in w.word_data.values():
                    data["manual"][:] = [
                        m for m in data["manual"] if m.get("mode") != "global" or m.get("term", m["text"]) != term
                    ]
            else:
                entry["manual"].remove(item)
            return self._finish()
        return False

    def get_scroll_position(self):
        return self._scroll_position

    def set_scroll_position(self, position):
        self._scroll_position = position
        self._pending_scroll_restore = True

    def clear_pending_scroll_restore(self):
        self._pending_scroll_restore = False

    def has_pending_scroll_restore(self):
        return self._pending_scroll_restore

    @pyqtSlot(str, float)
    def report_word_preview_scroll(self, panel_id, ratio):
        """接收 Word 双栏预览滚动比例并同步到另一侧。"""
        try:
            panel = str(panel_id or "").strip().lower()
            ratio_value = float(ratio)
        except (TypeError, ValueError):
            return
        self.main_window._sync_word_compare_scroll(panel, ratio_value)
