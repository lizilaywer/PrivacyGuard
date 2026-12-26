# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Keep the two Word panels scoped to the open document, including cold starts."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEnginePage
from PyQt6.QtWidgets import QApplication

from privacyguard.ui.word_preview_resources import WordPreviewLoad, WordPreviewResources, clear_word_view

STATUS = QWebEngineLoadingInfo.LoadStatus
STOP = QWebEnginePage.RenderProcessTerminationStatus


class Page(QObject):
    loadingChanged = pyqtSignal(object)
    renderProcessTerminated = pyqtSignal(object, int)

    def __init__(self):
        super().__init__()
        self.requests = []
        self.displayed = QUrl()

    def url(self):
        return self.displayed

    def requestedUrl(self):
        return self.requests[-1] if self.requests else QUrl()

    def load(self, url):
        self.requests.append(url)

    def isLoading(self):
        return False

    def finish(self, status, url=None):
        current = self.requestedUrl() if url is None else url
        self.loadingChanged.emit(SimpleNamespace(url=lambda: current, status=lambda: status))


class WordPreviewLoadTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-load-tests"])

    def setUp(self):
        self.w = w = QObject()
        w.word_doc = object()
        w.word_compare_mode = True
        w._word_preview_ready = w._word_replaced_ready = False
        w._word_preview_target_source_path = w._word_replaced_target_source_path = w.file_path = "test.docx"
        w._word_preview_resources = WordPreviewResources(w)
        w._on_word_preview_load_finished = Mock(side_effect=lambda ok: setattr(w, "_word_preview_ready", ok))
        w._on_word_replaced_load_finished = Mock(side_effect=lambda ok: setattr(w, "_word_replaced_ready", ok))
        w.info_bar_message = "keep prior notice"
        w._set_info_bar_message = Mock(side_effect=lambda msg: setattr(w, "info_bar_message", msg))
        w._clear_info_bar_message = Mock()
        self.page = Page()
        self.load = WordPreviewLoad(w, "original", self.page)
        self.load.load("<p>current</p>")
        self.url = self.page.requestedUrl()

    def expire(self):
        self.assertTrue(self.load._timer.isActive())
        self.load._timer.stop()
        self.load._timer.timeout.emit()

    def test_fresh_view_never_races_a_redundant_blank(self):
        view = Mock()
        empty = Page()
        view.page.return_value = empty
        clear_word_view(view)
        view.load.assert_not_called()
        empty.requests.append(QUrl("about:blank"))
        clear_word_view(view)
        view.load.assert_not_called()
        empty.requests.append(self.url)
        clear_word_view(view)
        view.stop.assert_called_once()
        view.load.assert_called_once_with(QUrl("about:blank"))

    def test_page_load_and_qt_callbacks_apply_only_once_and_only_to_the_current_url(self):
        self.page.finish(STATUS.LoadSucceededStatus, QUrl("about:blank"))
        self.load.dom_loaded(self.url.toString())
        self.page.displayed = self.url
        self.load.dom_loaded("file:///other")
        self.assertFalse(self.w._word_preview_ready)
        self.load.dom_loaded(self.url.toString())
        self.page.finish(STATUS.LoadSucceededStatus)
        self.w._on_word_preview_load_finished.assert_called_once_with(True)
        self.w._clear_info_bar_message.assert_not_called()

    def test_crash_retries_once_without_dropping_pending_edits(self):
        signal = self.page.renderProcessTerminated
        signal.emit(STOP.CrashedTerminationStatus, -1)
        self.page.finish(STATUS.LoadFailedStatus)
        self.load.load("other")
        self.w._set_info_bar_message.assert_not_called()
        self.expire()
        self.assertEqual(self.page.requests, [self.url, self.url])
        self.assertEqual(bytes(self.w._word_preview_resources._documents[self.url.path()]), b"<p>current</p>")
        signal.emit(STOP.AbnormalTerminationStatus, -2)
        self.assertFalse(self.load._timer.isActive())
        self.w._set_info_bar_message.assert_called_once_with(self.load.FAILED)
        self.page.displayed = self.url
        self.load.dom_loaded(self.url.toString())
        self.assertFalse(self.w._word_preview_ready)

    def test_new_session_at_the_same_path_cancels_retry_and_late_success(self):
        self.page.renderProcessTerminated.emit(STOP.CrashedTerminationStatus, -1)
        self.w._word_preview_resources.clear()
        self.load.load("<p>new</p>")
        self.assertNotEqual(self.url, self.page.requestedUrl())
        self.assertFalse(self.load._timer.isActive())
        self.page.finish(STATUS.LoadSucceededStatus, self.url)
        self.page.displayed = self.url
        self.load.dom_loaded(self.url.toString())
        self.assertFalse(self.w._word_preview_ready)
        self.page.finish(STATUS.LoadSucceededStatus)
        self.assertTrue(self.w._word_preview_ready)

    def test_cleared_resources_hidden_comparison_and_window_close_cancel_retry(self):
        for change in ("clear", "hide", "close", "path", "document"):
            with self.subTest(change=change):
                w = self.w
                w._closing = False
                w.word_compare_mode = True
                w.word_doc = object()
                w.file_path = "test.docx"
                page = Page()
                self.load = WordPreviewLoad(w, "replaced", page)
                self.load.load("test")
                page.renderProcessTerminated.emit(STOP.CrashedTerminationStatus, -1)
                if change == "clear":
                    w._word_preview_resources.clear()
                elif change == "hide":
                    w.word_compare_mode = False
                elif change == "close":
                    w._closing = True
                elif change == "path":
                    w.file_path = "other.docx"
                else:
                    w.word_doc = None
                self.expire()
                self.assertEqual(len(page.requests), 1)
                w._on_word_replaced_load_finished.assert_not_called()

    def test_dead_ready_page_is_invalidated_and_not_silently_reloaded(self):
        self.page.finish(STATUS.LoadSucceededStatus)
        self.assertTrue(self.w._word_preview_ready)
        self.page.renderProcessTerminated.emit(STOP.CrashedTerminationStatus, -1)
        self.assertFalse(self.w._word_preview_ready)
        self.assertFalse(self.load._timer.isActive())
        self.w._set_info_bar_message.assert_called_once_with(self.load.FAILED)

    def test_no_retry_for_normal_or_killed_renderer(self):
        self.page.renderProcessTerminated.emit(STOP.NormalTerminationStatus, 0)
        self.w._set_info_bar_message.assert_not_called()
        self.page.renderProcessTerminated.emit(STOP.KilledTerminationStatus, 0)
        self.assertFalse(self.load._timer.isActive())
        self.w._set_info_bar_message.assert_called_once_with(self.load.FAILED)
