# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Preview navigation exercises actual Qt delivery with synthetic inputs."""

import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import fitz
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QEventLoop, QPoint, QPointF, QRectF, QTimer, Qt
from PyQt6.QtGui import QNativeGestureEvent, QPointingDevice, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractSlider, QApplication, QFileDialog, QLabel, QMessageBox

from main import MainWindow, ZOOM_MIN, ZOOM_MAX
from privacyguard.ui.dialogs.settings_dialog import SettingsDialog
from privacyguard.ui.pdf_preview import quick_thumbnail
from privacyguard.ui.widgets import SinglePageCanvas
from privacyguard.utils.helpers_pdf import _hit_rect
from privacyguard.utils.config import ConfigManager
from privacyguard.utils.pdf_navigation import Gesture, PdfNavigationPreferences


class PreferenceTests(unittest.TestCase):
    def test_old_or_malformed_settings_fall_back_independently(self):
        defaults = PdfNavigationPreferences()
        self.assertEqual(PdfNavigationPreferences.from_value(None), defaults)
        self.assertEqual(PdfNavigationPreferences.from_value({"pinch": [], "wheel": "fast", "edge": True}),
                         PdfNavigationPreferences(wheel="fast"))
        self.assertLess(defaults.pinch_log_delta(0.07), 0.07)
        self.assertEqual(defaults.pinch_log_delta(float("nan")), 0)
        self.assertAlmostEqual(defaults.wheel_delta(0, 120), 0.10)
        self.assertLess(PdfNavigationPreferences(pinch="gentle").pinch_log_delta(0.07), defaults.pinch_log_delta(0.07))

    def test_momentum_cannot_unlock_a_finished_turn(self):
        gesture = Gesture()
        gesture.observe(1, begin=True, phased=True)
        gesture.turned = True
        gesture.observe(3, momentum=True, phased=True)
        self.assertTrue(gesture.turned)
        gesture.observe(4, begin=True, phased=True)
        self.assertFalse(gesture.turned)
        self.assertEqual(gesture.step(50, 86), 0)
        self.assertEqual(gesture.step(-50, 86), 0)
        self.assertEqual(gesture.step(-37, 86), -1)

    def test_settings_cancel_and_save_round_trip_and_word_visibility(self):
        class LocalConfig(ConfigManager):
            _instance = None

        app = QApplication.instance() or QApplication(["pg-navigation-settings"])
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "config.json"
            config = LocalConfig(str(path))
            dialog = SettingsDialog(config_manager=config, doc_context="pdf", navigation_platform="darwin")
            self.assertEqual(dialog.settings_nav.count(), 5)
            dialog.settings_nav.setCurrentRow(4)
            self.assertIn("浏览与手势", dialog.settings_nav.currentItem().text())
            dialog._pdf_navigation_inputs["pinch"].setCurrentIndex(0)
            dialog.reject()
            self.assertFalse(path.exists())

            dialog = SettingsDialog(config_manager=config, doc_context="pdf", navigation_platform="darwin")
            chosen = {"pinch": "gentle", "wheel": "fast", "edge": "off"}
            for key, value in chosen.items():
                combo = dialog._pdf_navigation_inputs[key]
                combo.setCurrentIndex(combo.findData(value))
            dialog.save_settings()
            LocalConfig._instance = None
            config = LocalConfig(str(path))
            self.assertEqual(config.get("ui.pdf_navigation"), chosen)
            dialog = SettingsDialog(config_manager=config, doc_context="word")
            self.assertEqual(dialog.settings_nav.count(), 2)
            self.assertFalse(dialog._pdf_navigation_inputs["edge"].isVisibleTo(dialog))
            self.assertEqual(dialog.pdf_navigation.to_value(), chosen)
            dialog.reject()
        app.processEvents()

    def test_windows_settings_hide_independent_pinch_but_preserve_saved_preference(self):
        class LocalConfig(ConfigManager):
            _instance = None

        app = QApplication.instance() or QApplication(["pg-windows-navigation-settings"])
        with tempfile.TemporaryDirectory() as root:
            config = LocalConfig(str(Path(root) / "config.json"))
            config.set("ui.pdf_navigation", {"pinch": "gentle", "wheel": "balanced", "edge": "guarded"}, persist=False)
            dialog = SettingsDialog(config_manager=config, doc_context="pdf", navigation_platform="win32")
            self.assertEqual(set(dialog._pdf_navigation_inputs), {"wheel", "edge"})
            labels = [label.text() for label in dialog._settings_sections[-1].findChildren(QLabel)]
            self.assertIn("Ctrl + 滚轮缩放", labels)
            self.assertFalse(any("⌘" in text for text in labels))
            combo = dialog._pdf_navigation_inputs["wheel"]
            event = QWheelEvent(QPointF(), QPointF(), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            app.sendEvent(combo, event)
            self.assertEqual(combo.currentData(), "balanced")
            combo.setCurrentIndex(combo.findData("fast"))
            dialog.save_settings()
            self.assertEqual(config.get("ui.pdf_navigation"), {"pinch": "gentle", "wheel": "fast", "edge": "guarded"})


class PreviewInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["pg-navigation-tests"])
        cls.root = tempfile.TemporaryDirectory(prefix="pg-nav-")
        cls.addClassCleanup(cls.root.cleanup)
        cls.path = Path(cls.root.name) / "sample.pdf"
        cls.other = Path(cls.root.name) / "other.pdf"
        with fitz.open() as pdf:
            for _ in range(4):
                page = pdf.new_page(width=450, height=950)
                page.insert_text((35, 75), "PRIVATE")
                page.insert_text((35, 160), "PUBLIC")
            pdf.save(cls.path)
            pdf.save(cls.other)

    def setUp(self):
        self.window = MainWindow()
        self.addCleanup(self.close_window)
        self.window._pdf_navigation_platform = "darwin"
        self.window.pdf_navigation = PdfNavigationPreferences()
        self.window.show()
        with patch.object(self.window, "_maybe_restore_session_draft", return_value=False):
            self.window._handle_dropped_files([str(self.path)])
        self.app.processEvents()
        self.assertIsNotNone(self.window.doc)
        self.set_zoom(1.0)

    def close_window(self):
        if not sip.isdeleted(self.window):
            self.window.close()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_desktop_rail_masks_navigation_invalidation_and_ownership(self):
        w = self.window
        w.resize(1440, 900)
        w.review_dock.hide()
        self.app.processEvents()
        w.render_view()
        self.app.processEvents()
        rail = w.page_rail.listing
        self.assertTrue(rail.isVisible())
        rail._load_one()
        self.assertIn(0, rail.cache)
        self.assertTrue(rail.cache[0])
        # Outside the text area the original page is white. Compare the actual rendered pixels.
        w.page_data[0]["manual"].append(QRectF(30, 320, 380, 150))
        w.render_view()
        def sample():
            pm = rail.viewport().grab()
            ratio = pm.devicePixelRatioF()
            return pm.toImage().pixelColor(round(pm.width()/2), round(60 * ratio)).lightness()
        w.rb_black.click()
        self.assertLess(sample(), 20)
        w.rb_white.click()
        self.assertGreater(sample(), 240)
        QTest.mouseClick(rail.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(52, 200))
        self.assertEqual(w.current_page, 1)
        w.set_page_view_mode(True)
        self.assertFalse(rail.isVisible())
        self.assertFalse(rail.cache)
        self.assertFalse(rail.work.isActive())
        w.set_page_view_mode(False)
        self.app.processEvents()
        self.assertTrue(rail.isVisible())
        w._cleanup_before_open()
        self.app.processEvents()
        self.assertFalse(rail.cache)
        self.assertFalse(rail.work.isActive())

    def test_region_toolbar_export_is_separate_and_cancel_preserves_segments(self):
        w = self.window
        w.resize(1440, 900)
        self.app.processEvents()
        w.page_data[0]["manual"].append(QRectF(20, 40, 160, 90))
        w.btn_extract.click()
        w._on_extract_region_selected(0, 20, 170)
        self.app.processEvents()
        self.assertTrue(w.btn_result_export.isVisible())
        self.assertTrue(w.btn_save.isHidden())
        actions = {b: action for action, b in w._toolbar_overflow_proxies}
        self.assertEqual(actions[w.btn_save].text(), "导出主文档")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as question, \
                patch.object(QFileDialog, "getSaveFileName") as select_path:
            w.btn_result_export.click()
            self.assertEqual(question.call_args.args[1], "提取的是原文")
            self.assertEqual(question.call_args.args[-1], QMessageBox.StandardButton.No)
            select_path.assert_not_called()
            w.btn_region_exit.click()
            self.assertTrue(w._extract_active)
            self.assertEqual(len(w._extract_segments[0]), 1)
            question.return_value = QMessageBox.StandardButton.Yes
            w.btn_region_exit.click()
        self.assertFalse(w._extract_active)
        self.assertTrue(w.btn_save.isVisible())
        self.assertFalse(w.btn_result_export.isVisible())

    def test_refresh_does_not_hide_a_running_batch_cancel_button(self):
        w = self.window
        try:
            w.active_task_type = "batch_replace"
            w.btn_cancel_scan.show()
            w._sync_ui_mode()
            self.assertTrue(w.progress_shell.isVisible() and w.btn_cancel_scan.isVisible())
        finally:
            w.active_task_type = None
            w.btn_cancel_scan.hide()
            w._sync_ui_mode()
        self.assertFalse(w.progress_shell.isVisible())

    def test_keyboard_zoom_accepts_shift_plus_and_keypad_without_changing_wheel(self):
        w = self.window
        mods = Qt.KeyboardModifier
        with patch.object(w, "zoom_in") as zoom:
            for platform, modifier in (("win32", mods.ControlModifier), ("darwin", mods.MetaModifier)):
                w._pdf_navigation_platform = platform
                for extra in (mods.ShiftModifier, mods.KeypadModifier):
                    QTest.keyClick(w, Qt.Key.Key_Plus, modifier | extra)
                    self.assertFalse(w._is_preview_zoom_modifier(modifier | extra))
            QTest.keyClick(w, Qt.Key.Key_Plus, mods.AltModifier)
            self.assertEqual(zoom.call_count, 4)

    def test_direction_review_keeps_original_until_explicit_rotation_and_undo(self):
        from privacyguard.ui.dialogs.direction_review_dialog import DirectionReviewDialog
        from privacyguard.ui.direction_review import open_direction_review
        from privacyguard.utils.scan_state import accept_pdf_result, direction_pages

        w = self.window
        info = {0: dict(turn=90, whole=True, review=False),
                1: dict(turn=270, whole=False, review=False),
                2: dict(turn=180, whole=True, review=True),
                3: dict(turn=270, whole=True, review=False)}
        accept_pdf_result(w, {"__scan_meta__": {"directions": info}}, targeted=True)
        w.page_data[0]["manual"] = [
            dict(rect=QRectF(10, 100, 20, 90), replace_text="甲", reading_turn=90)]
        w.page_data[0]["_pending"] = [
            dict(rect=QRectF(20, 400, 22, 86), status="suggested", reading_turn=90)]
        w._capture_undo_state()
        w.refresh_review()
        self.assertFalse(w.review_panel.direction_button.isHidden())
        original = w.doc

        def cancel(d):
            self.assertIs(d.parent(), w)
            self.assertEqual(d.number, 2)  # uncertain first
            self.assertEqual(d.turn, 180)
            self.assertFalse(d._image.isNull())
            self.assertEqual(d._bulk, {0: -90, 3: -270})
            d.original.click()
            self.assertFalse(d.rotate_one.isEnabled())
            d.left.click()
            self.assertEqual(d.turn, 90)
            d.right.click()
            d.page_list.setCurrentIndex(d.order.index(1))
            self.assertEqual(d.turn, 0)  # partial image only
            return d.DialogCode.Rejected

        with patch.object(DirectionReviewDialog, "exec", cancel):
            open_direction_review(w)
        self.assertIs(w.doc, original)
        self.assertEqual(direction_pages(w.page_data), info)

        def turn(d):
            d.page_list.setCurrentIndex(d.order.index(0))
            self.assertTrue(d.rotate_one.isEnabled())
            self.assertEqual(d.turn, 90)
            d.rotate_one.click()
            return d.result()

        with patch.object(DirectionReviewDialog, "exec", turn):
            open_direction_review(w)
        self.assertEqual(w.doc[0].rotation, 270)
        self.assertTrue(w._pdf_modified)
        self.assertEqual(w.page_data[0]["manual"][0]["reading_turn"], 0)
        self.assertEqual(w.page_data[0]["manual"][0]["rect"], QRectF(100, 420, 90, 20))
        self.assertEqual(w.page_data[0]["_pending"][0]["rect"], QRectF(400, 408, 86, 22))
        self.assertNotIn(0, direction_pages(w.page_data))
        w.undo()
        self.assertEqual(w.doc[0].rotation, 0)
        self.assertEqual(w.page_data[0]["manual"][0]["reading_turn"], 90)
        self.assertEqual(direction_pages(w.page_data), info)
        w.redo()
        self.assertEqual(w.doc[0].rotation, 270)
        self.assertEqual(w.page_data[0]["manual"][0]["reading_turn"], 0)

    def test_direction_bulk_is_one_edit_excludes_mixed_and_rolls_back_on_error(self):
        from privacyguard.ui.dialogs.direction_review_dialog import DirectionReviewDialog
        from privacyguard.ui.direction_review import open_direction_review
        from privacyguard.utils.pdf_page_edit import PageEdit

        w = self.window
        for i, turn in enumerate((90, 270, 180, 180)):
            w.page_data[i]["_direction"] = dict(turn=turn, whole=i != 1, review=i == 2)
        w._capture_undo_state()
        original = w.doc

        def bulk(d):
            d.left.click()  # manual preview must not override suggestions
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                d.rotate_all.click()
            return d.result()

        with patch.object(DirectionReviewDialog, "exec", bulk):
            with (patch.object(PageEdit, "commit", side_effect=ValueError),
                  patch.object(QMessageBox, "warning") as warning):
                open_direction_review(w)
                warning.assert_called_once()
            self.assertIs(w.doc, original)
            self.assertEqual([p.rotation for p in w.doc], [0]*4)
            with patch.object(w, "_ensure_edit_permission", return_value=False):
                open_direction_review(w)
            self.assertIs(w.doc, original)
            open_direction_review(w)
        self.assertEqual([p.rotation for p in w.doc], [270, 0, 0, 180])
        w.undo()
        self.assertEqual([p.rotation for p in w.doc], [0]*4)

    def test_word_views_are_lazy_released_and_safe_to_reopen(self):
        from docx import Document
        from privacyguard.ui import word_preview_resources as resources

        w = self.window
        original_doc = w.doc
        self.assertIsNone(w.word_preview)
        self.assertIsNone(w._word_preview_resources)
        source = Path(self.root.name) / "deferred.docx"
        doc = Document()
        doc.add_paragraph("EXAMPLE")
        doc.save(source)
        with patch.object(resources, "QWebEngineView", side_effect=RuntimeError), patch.object(QMessageBox, "critical"):
            self.assertFalse(w._open_word_docx(str(source)))
        self.assertIs(w.doc, original_doc)
        self.assertFalse(original_doc.is_closed)
        self.assertFalse(w._word_loads)
        for _ in range(2):
            self.assertTrue(w._open_word_docx(str(source)))
            views = (w.word_preview, w.word_preview_replaced)
            self.assertTrue(views[0].page().profile().isOffTheRecord())
            self.assertEqual(w.original_panel_layout.count(), 1)
            self.assertEqual(w.replaced_panel_layout.count(), 1)
            # Switch with outstanding asynchronous loads.
            w._open_pdf_file(str(self.path))
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()
            self.assertFalse(w._word_loads)
            self.assertIsNone(w.word_preview)
            self.assertIsNone(w.word_preview_replaced)
            self.assertTrue(all(sip.isdeleted(view) for view in views))
            self.assertFalse(w._word_preview_resources._documents)
            self.assertFalse(w._word_preview_resources._images)
            self.assertFalse(w._word_scroll_sync_timer.isActive())
            self.assertEqual(w.doc_type, "pdf")

    def test_word_preview_recovers_missing_native_completion_across_documents(self):
        from docx import Document
        from PIL import Image

        from privacyguard.diagnostics import _verify_word_image
        from privacyguard.ui.word_preview_resources import ensure_word_views

        # Reproduce a cold WebEngine navigation which reports only about:blank.
        w = self.window
        w.word_replace_rules = []
        ensure_word_views(w)
        page = w.word_preview.page()
        page.loadingChanged.disconnect(w._word_loads["original"]._changed)
        previous = ""
        image = Path(self.root.name) / "preview.png"
        Image.new("RGB", (40, 30), "blue").save(image)
        for label in ("FIRST", "SECOND"):
            source = Path(self.root.name) / f"{label}.docx"
            doc = Document()
            doc.add_paragraph(label)
            doc.add_picture(str(image))
            doc.save(source)
            w._open_word_docx(str(source))
            self.assertEqual(w.file_path, str(source))
            if previous:
                self.assertNotEqual(w._word_preview_resources.document_url("original").toString(), previous)
                w.bridge.preview_loaded(previous)
                self.assertFalse(w._word_preview_ready)
            _verify_word_image(w)
            self.assertEqual(page.url(), w._word_preview_resources.document_url("original"))
            previous = page.url().toString()
            result = []
            page.runJavaScript("document.body.textContent", result.append)
            limit = time.monotonic() + 3
            while not result and time.monotonic() < limit:
                QTest.qWait(10)
            self.assertTrue(result)
            self.assertIn(label, result[0])
            if label == "SECOND":
                self.assertNotIn("FIRST", result[0])

    def set_zoom(self, value):
        self.window.zoom_level = value
        self.window.render_view()
        scroll = self.window.scroll
        canvas = self.window.canvas_left
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            QTest.qWait(10)
            viewport = scroll.viewport()
            if (self.window.zoom_level == value and not canvas.pixmap().isNull()
                    and canvas.size() == canvas.sizeHint()
                    and scroll.verticalScrollBar().maximum() >= canvas.height() - viewport.height()
                    and scroll.horizontalScrollBar().maximum() >= canvas.width() - viewport.width()):
                return
        self.fail(f"Zoom {value} did not settle: {self.window.zoom_level}, "
                  f"canvas {canvas.size()} expected {canvas.sizeHint()}, viewport {scroll.viewport().size()}")

    def wheel(self, pixels=0, angle=0, phase=Qt.ScrollPhase.NoScrollPhase,
              mods=Qt.KeyboardModifier.NoModifier, receiver=None, horizontal=0):
        target = receiver or self.window.scroll.viewport()
        pos = QPoint(30, 40)
        event = QWheelEvent(QPointF(pos), QPointF(target.mapToGlobal(pos)), QPoint(horizontal, pixels),
                            QPoint(0, angle), Qt.MouseButton.NoButton, mods, phase, False)
        self.app.sendEvent(target, event)
        return event.isAccepted()

    def pinch(self, value, kind=Qt.NativeGestureType.ZoomNativeGesture, target=None):
        viewport = (self.window.page_grid_scroll if self.window.page_view_mode else self.window.scroll).viewport()
        target = target or viewport
        pos = QPoint(30, 40)
        event = QNativeGestureEvent(kind, QPointingDevice.primaryPointingDevice(), 2, QPointF(pos),
                                    QPointF(pos), QPointF(target.mapToGlobal(pos)), value, QPointF())
        self.app.sendEvent(target, event)

    def wait_for_preview_zoom(self):
        timer = self.window._preview_zoom_timer
        self.assertTrue(timer.isActive(), "Expected a queued zoom frame")
        loop = QEventLoop()
        deadline = QTimer()
        deadline.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        deadline.timeout.connect(loop.quit)
        deadline.start(3000)
        try:
            loop.exec()
        finally:
            deadline.stop()
            timer.timeout.disconnect(loop.quit)
        self.assertFalse(timer.isActive(), "Timed out waiting for the zoom frame")
        self.assertIsNone(self.window._pending_preview_zoom)

    def draw_private(self, canvas):
        scale = canvas.zoom_scale
        def point(x, y):
            return QPoint(round(x * scale), round(y * scale))
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=point(28, 54))
        QTest.mouseMove(canvas, point(96, 88))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=point(96, 88))
        self.assertEqual(len(self.window.page_data[0]["manual"]), 1)
        rect = _hit_rect(self.window.page_data[0]["manual"][0])
        self.assertTrue(rect.contains(QRectF(35, 63, 45, 16)))
        self.assertFalse(rect.contains(QPointF(40, 160)))

    def test_pixel_density_changes_keep_mouse_coordinates_and_logical_size(self):
        w = self.window
        w.manual_replace_prompt = False
        canvas = w.canvas_left
        self.set_zoom(1.25)
        for density in (1.0, 1.25, 1.5, 2.0):
            with self.subTest(density=density), patch.object(SinglePageCanvas, "devicePixelRatioF", return_value=density):
                w._refresh_preview_density()
                pm = canvas.pixmap()
                self.assertAlmostEqual(pm.devicePixelRatio(), density)
                self.assertAlmostEqual(pm.deviceIndependentSize().width(), 450 * 1.25, delta=1)
                self.assertAlmostEqual(pm.deviceIndependentSize().height(), 950 * 1.25, delta=1)
                self.draw_private(canvas)
                QTest.mouseClick(canvas, Qt.MouseButton.RightButton, pos=QPoint(60, 90))
                self.assertEqual(w.page_data[0]["manual"], [])
                w._queue_density_refresh()
                self.assertTrue(w._density_timer.isActive())
                w._reset_pdf_navigation()
                self.assertFalse(w._density_timer.isActive())

    def test_downsampled_surface_paints_full_page_and_origin_can_start_a_mask(self):
        from PyQt6.QtGui import QColor, QPixmap

        canvas = SinglePageCanvas()
        self.addCleanup(canvas.close)
        pm = QPixmap(60, 40)
        pm.setDevicePixelRatio(0.5)
        pm.fill(QColor("red"))
        manual = []
        canvas.update_content(pm, 2.0, [], manual)
        canvas.resize(canvas.sizeHint())
        self.assertEqual((canvas.width(), canvas.height()), (120, 80))
        frame = canvas.grab()
        color = frame.toImage().pixelColor(round(112 * frame.devicePixelRatio()), round(75 * frame.devicePixelRatio()))
        self.assertEqual(color.name(), "#ff0000")
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=QPoint(12, 20))
        canvas.start_point = QPointF(0, 0)
        QTest.mouseMove(canvas, QPoint(84, 58))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=QPoint(84, 58))
        self.assertEqual(len(manual), 1)
        self.assertEqual(_hit_rect(manual[0]), QRectF(0, 0, 42, 29))

    def test_failed_multi_page_and_bookmark_edits_leave_all_state_untouched(self):
        w = self.window
        w.page_data[3]["manual"].append(QRectF(33, 60, 63, 21))
        w._ocr_processed_pages = {1, 3}
        w._capture_undo_state()
        w.set_page_view_mode(True)
        w.grid_selected_pages = {0, 2}
        live = w.doc
        revision = w._document_generation
        undo_len = len(w._undo_stack)
        original_delete = fitz.Document.delete_page
        changed = []

        def fail_late(doc, idx):
            if changed:
                raise RuntimeError("second deletion failed")
            changed.append(idx)
            return original_delete(doc, idx)

        with (patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
              patch.object(QMessageBox, "critical") as refused,
              patch.object(fitz.Document, "delete_page", fail_late)):
            w._delete_selected_pages()
            self.assertEqual(changed, [2])
            refused.assert_called_once()
        with (patch("privacyguard.utils.pdf_workspace.remap_bookmarks", side_effect=ValueError("bookmark")),
              patch.object(QMessageBox, "warning") as refused):
            w._insert_blank_page_after_selected()
            refused.assert_called_once()
        self.assertIs(w.doc, live)
        self.assertEqual(len(w.doc), 4)
        self.assertEqual(w.grid_selected_pages, {0, 2})
        self.assertEqual(w._ocr_processed_pages, {1, 3})
        self.assertEqual(w.page_data[3]["manual"], [QRectF(33, 60, 63, 21)])
        self.assertEqual(w._document_generation, revision)
        self.assertEqual(len(w._undo_stack), undo_len)
        self.assertFalse(w._pdf_modified)
        w._insert_blank_page_after_selected()
        self.assertEqual(len(w.doc), 5)
        self.assertEqual(w._ocr_processed_pages, {1, 4})
        w.undo()
        self.assertEqual(len(w.doc), 4)
        self.assertEqual(w._ocr_processed_pages, {1, 3})

    def test_cancelled_permissions_do_not_disturb_reading_and_authorized_edits(self):
        from main import PasswordOpenDialog
        from PyQt6.QtWidgets import QDialog, QInputDialog

        w = self.window
        source = Path(self.root.name) / "permissions.pdf"
        with fitz.open(self.path) as doc:
            doc.set_toc([[1, "Last", 4]])
            doc.save(source, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="open-test",
                     owner_pw="edit-test", permissions=fitz.PDF_PERM_PRINT)

        def read_only(dialog):
            dialog.input_password.setText("open-test")
            dialog._action = "open"
            return QDialog.DialogCode.Accepted

        with (patch.object(PasswordOpenDialog, "exec", read_only),
              patch.object(w, "_maybe_restore_session_draft", return_value=False)):
            w._handle_dropped_files([str(source)])
        self.assertFalse(w.doc.permissions & fitz.PDF_PERM_MODIFY)
        with (patch.object(QInputDialog, "getText", side_effect=[("test-error", True), ("", False)]),
              patch.object(QMessageBox, "warning") as refused):
            w.btn_extract.click()
            refused.assert_called_once()
            self.assertFalse(w.btn_extract.isChecked())
            self.assertFalse(getattr(w, "_extract_active", False))
        w.set_page_view_mode(True)
        w.grid_selected_pages = {3}
        with (patch.object(QInputDialog, "getText", side_effect=[("open-test", True), ("", False)]),
              patch.object(QMessageBox, "warning") as refused):
            w._rotate_selected_pages(90)
            refused.assert_called_once()
        self.assertEqual(w.doc[3].rotation, 0)
        self.assertEqual(w._pdf_auth_password, "open-test")
        self.assertFalse(w.doc.permissions & fitz.PDF_PERM_MODIFY)
        self.assertEqual(w.doc.get_toc(), [[1, "Last", 4]])
        self.assertEqual([p.get_text().split() for p in w.doc], [["PRIVATE", "PUBLIC"]] * 4)
        with patch.object(QInputDialog, "getText", return_value=("edit-test", True)) as prompt:
            w._rotate_selected_pages(90)
            self.assertEqual(w.doc[3].rotation, 90)
            w.undo()
            self.assertEqual(w.doc[3].rotation, 0)
            w.redo()
            self.assertEqual(w.doc[3].rotation, 90)
            w.enter_extract_mode()
            self.assertTrue(w._extract_active)
            w.exit_extract_mode()
            prompt.assert_called_once()
        self.assertEqual([p.get_text().split() for p in w.doc], [["PRIVATE", "PUBLIC"]] * 4)
        self.assertEqual(w.doc.get_toc(), [[1, "Last", 4]])
        with fitz.open(source) as original:
            self.assertTrue(original.authenticate("open-test"))
            self.assertEqual(original[3].rotation, 0)

    def test_insertion_checks_copy_permission_before_altering_page_order(self):
        from PyQt6.QtWidgets import QInputDialog

        w = self.window
        source = Path(self.root.name) / "no-copy.pdf"
        with fitz.open() as doc:
            doc.new_page().insert_text((20, 30), "ADDED")
            doc.save(source, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="",
                     owner_pw="edit-test", permissions=fitz.PDF_PERM_PRINT)
        w.set_page_view_mode(True)
        w.grid_selected_pages = {0}
        with (patch.object(QFileDialog, "getOpenFileNames", return_value=([str(source)], "PDF")),
              patch.object(QMessageBox, "warning"),
              patch.object(QInputDialog, "getText", side_effect=[("", False), ("edit-test", True)])):
            w._insert_file_after_selected()
            self.assertEqual(len(w.doc), 4)
            w._insert_file_after_selected()
            self.assertEqual(len(w.doc), 5)
            self.assertEqual(w.doc[1].get_text().strip(), "ADDED")

    def test_region_tools_are_pinned_labelled_and_fit_after_dock_changes(self):
        from PyQt6.QtCore import QRect
        from PyQt6.QtWidgets import QPushButton

        w = self.window
        w._base_min_window_width = 1120  # 固定默认值，避免本机自定义最小宽度改变模拟窗口
        w._enforce_toolbar_min_width()
        screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 1920, 1080))
        row = w.toolbar
        for scale, width, dock in ((1, 1440, False), (1.25, 800, False), (1.5, 800, True),
                                   (2, 1024, True), (1, 1024, False), (1, 1440, False)):
            with (self.subTest(scale=scale, width=width, dock=dock),
                  patch.object(w, "screen", return_value=screen),
                  patch.object(w, "_get_display_scale_factor", return_value=scale)):
                w.resize(width, 700)
                w.review_dock.setVisible(dock)
                w._refresh_toolbar_responsiveness()
                for _ in range(4):
                    self.app.processEvents()
                self.assertEqual(w.width(), width)
                proxies = [b for _, b in w._toolbar_overflow_proxies]
                self.assertEqual(len(set(proxies)), len(proxies))
                self.assertEqual(bool(proxies), w.btn_more.isVisible())
                self.assertEqual(w.btn_extract.size(), w.btn_crop.size())
                for button, title in ((w.btn_extract, "提取"), (w.btn_crop, "截去")):
                    self.assertTrue(button.isVisible() and button.isEnabled())
                    self.assertEqual(button.text(), title)
                    self.assertFalse(button.icon().isNull())
                    self.assertGreaterEqual(button.width(), button.sizeHint().width())
                    self.assertNotIn(button, proxies)
                self.assertLess(w.btn_extract.x(), w.btn_crop.x())
                for button in (w.btn_open, w.btn_save, w.btn_scan, w.btn_undo, w.btn_redo,
                               w.btn_reset, w.cb_page_view, w.btn_review, w.btn_remove_watermark,
                               w.rb_black, w.rb_white, w.rb_color, w.btn_encrypt, w.btn_bookmark,
                               w.btn_search, w.btn_fit_utility, w.btn_settings):
                    self.assertNotEqual(button.isVisible(), button in proxies, button.toolTip())
                bounds = []
                for button in row.findChildren(QPushButton):
                    if button.isVisible():
                        rect = QRect(button.mapTo(row, QPoint()), button.size())
                        self.assertTrue(row.rect().contains(rect), (button.text(), rect))
                        self.assertFalse(any(r.intersects(rect) for r in bounds), (button.text(), rect))
                        bounds.append(rect)
                if width == 1440:
                    self.assertFalse(proxies)

    def test_narrow_menu_proxies_and_pinned_controls_share_real_page_modes(self):
        w = self.window
        w._base_min_window_width = 1120
        w._enforce_toolbar_min_width()
        w.resize(800, 650)
        w.review_dock.show()
        for _ in range(4):
            self.app.processEvents()
        self.assertTrue(w.btn_more.isVisible())
        proxies = {button: action for action, button in w._toolbar_overflow_proxies}
        with patch.object(w.toolbar_more_menu, "popup"):
            w.btn_more.click()
        self.assertFalse(proxies[w.btn_redo].isEnabled())
        self.assertTrue(proxies[w.cb_page_view].isCheckable())
        proxies[w.cb_page_view].trigger()
        self.assertTrue(w.page_view_mode)
        w.btn_extract.click()
        self.assertTrue(w._extract_active and w.btn_extract.isChecked())
        self.assertFalse(w.page_view_mode)
        w.review_dock.hide()
        for _ in range(4):
            self.app.processEvents()
        self.assertTrue(w.btn_extract.isVisible() and w.btn_extract.isChecked())
        w.btn_crop.click()
        self.assertFalse(w._extract_active or w.btn_extract.isChecked())
        self.assertTrue(w._crop_active and w.btn_crop.isChecked())
        w.btn_crop.click()
        self.assertFalse(w._crop_active)
        w._cleanup_before_open()
        for mode in ("word", "image_merge", "batch", "idle"):
            w._set_ui_mode(mode)
            for button in (w.btn_extract, w.btn_crop, w.btn_reset):
                self.assertFalse(button.isVisible(), (mode, button.objectName()))


    def test_crop_preview_live_cancel_apply_undo_and_reset_prompt(self):
        w = self.window
        w.resize(1300, 825)
        w.manual_replace_prompt = True
        mask = QRectF(20, 145, 90, 19)
        w.page_data[0]["manual"] = [mask]
        w._capture_undo_state()
        w.render_view()
        w.btn_crop.click()
        self.addCleanup(w.exit_crop_mode)
        for _ in range(4):
            self.app.processEvents()
        self.set_zoom(1.0)  # 窗口尺寸变化后会自动适应页面，固定点和像素的比例。
        self.assertTrue(w.crop_preview.isVisible())
        self.assertTrue(w.canvas_left.cutting)
        w.cb_page_view.click()
        self.assertFalse(w.page_view_mode or w.cb_page_view.isChecked())
        before = self.path.read_bytes()
        sheet = w.canvas_left
        for answer in (QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes):
            start, end = QPoint(60, 120), QPoint(70, 95)
            QTest.mousePress(sheet, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(sheet, end)
            self.app.processEvents()
            self.assertEqual(sheet.current_rect.height(), 25)
            self.assertFalse(w.crop_preview.grab().isNull())
            with patch.object(QMessageBox, "question", return_value=answer) as confirm:
                QTest.mouseRelease(sheet, Qt.MouseButton.LeftButton, pos=end)
                self.assertEqual(confirm.call_args.args[-1], QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.No:
                self.assertEqual(w.doc[0].rect.height, 950)
                self.assertEqual(_hit_rect(w.page_data[0]["manual"][0]), mask)
        self.assertEqual(w.doc[0].rect.height, 925)
        self.assertEqual(w.doc[1].rect.height, 950)
        self.assertEqual(_hit_rect(w.page_data[0]["manual"][0]), mask.translated(0, -25))
        w.undo()
        self.assertEqual(w.doc[0].rect.height, 950)
        self.assertEqual(_hit_rect(w.page_data[0]["manual"][0]), mask)
        w.redo()
        self.assertEqual(w.doc[0].rect.height, 925)
        w.resize(800, 620)
        for _ in range(4):
            self.app.processEvents()
        self.assertFalse(w.crop_preview.isVisible())
        self.assertTrue(w.btn_crop.isVisible())
        w.btn_crop.click()
        self.assertFalse(sheet.vertical_select_mode or sheet.cutting)
        self.assertTrue(sheet.manual_replace_prompt)
        self.assertEqual(before, self.path.read_bytes())

    def test_crop_invalid_busy_and_stale_selection_keep_page(self):
        w = self.window
        w.btn_crop.click()
        with patch.object(QMessageBox, "warning") as warning, patch.object(QMessageBox, "question") as confirm:
            w._on_crop_region_selected(0, -11, 990)
            w._on_crop_region_selected(0, 0, 0.5)
            w._on_crop_region_selected(0, 120, float("inf"))
            self.assertEqual(warning.call_count, 2)
            confirm.assert_not_called()
            with patch.object(w, "_structural_ops_locked_by_scan", return_value=True):
                w._on_crop_region_selected(0, 90, 120)
            confirm.assert_not_called()
            def changed(*_args):
                w.current_page = 1
                return QMessageBox.StandardButton.Yes
            confirm.side_effect = changed
            w._on_crop_region_selected(0, 90, 120)
        self.assertEqual(w.doc[0].rect.height, 950)
        self.assertEqual(w.doc[1].rect.height, 950)
        w.btn_crop.click()

    def test_extract_fit_and_prevent_silent_source_version_changes(self):
        w = self.window
        w.btn_crop.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w._on_crop_region_selected(0, 90, 135)
        self.assertEqual(w.doc[0].rect.height, 905)
        w.btn_extract.click()
        self.addCleanup(w.exit_extract_mode)
        w._on_extract_region_selected(0, 10, 200)
        self.assertEqual(len(w._extract_result_doc), 1)
        w.fit_page()
        self.app.processEvents()
        self.assertEqual(w.canvas_right.zoom_scale, w.zoom_level)
        self.assertLessEqual(w.canvas_left.sizeHint().width() + w.canvas_right.sizeHint().width(),
                             w.scroll.width() - 60)
        self.assertEqual(w.btn_save.text(), "导出主文档")
        w.undo()
        self.assertEqual(w.doc[0].rect.height, 905)
        w.set_page_view_mode(True)
        self.assertFalse(w.page_view_mode)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as confirm:
            w.reset_document()
            self.assertEqual(confirm.call_args.args[1], "退出提取模式")
        self.assertTrue(w._extract_active and w._extract_has_unsaved())
        self.assertEqual(len(w._extract_result_doc), 1)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.btn_extract.click()
        self.assertFalse(w._extract_active)
        w.undo()
        self.assertEqual(w.doc[0].rect.height, 950)

    def test_extraction_confirm_only_unsaved_changes_and_keep_existing_report(self):
        w = self.window
        w.btn_extract.click()
        self.addCleanup(w.exit_extract_mode)
        w._on_extract_region_selected(0, 20, 200)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as refuse:
            w.btn_crop.click()
            self.assertTrue(w.btn_extract.isChecked())
            self.assertFalse(w.btn_crop.isChecked())
            w._handle_dropped_files([str(self.other)])
            self.assertEqual(w.file_path, str(self.path))
            self.assertFalse(w.close())
            self.assertEqual(refuse.call_count, 3)
            self.assertTrue(w._extract_active)
        target = Path(self.root.name) / "extract.pdf"
        old = target.with_name("extract_提取报告.txt")
        old.write_text("preserve", encoding="utf-8")
        w.page_data[0]["_pending"] = [dict(rect=QRectF(33, 60, 63, 21))]
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as confirm,
              patch.object(QMessageBox, "information"),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok),
              patch.object(QMessageBox, "clickedButton",
                           lambda box: next(btn for btn in box.buttons() if btn.text() == "导出报告"))):
            w._finish_extract()
            confirm.assert_called_once()
            self.assertIn("提取的是原文", confirm.call_args.args)
        self.assertEqual(old.read_text(encoding="utf-8"), "preserve")
        self.assertTrue(target.with_name("extract_提取报告 (2).txt").is_file())
        self.assertFalse(w._extract_has_unsaved())
        with patch.object(QMessageBox, "question") as prompt:
            self.assertTrue(w._confirm_discard_extraction())
            prompt.assert_not_called()
        w._on_extract_region_selected(1, 60, 210)
        self.assertTrue(w._extract_has_unsaved())
        w.page_data[0]["_pending"] = []

    def test_redraw_after_reset_reenables_actual_export_button(self):
        w = self.window
        w.manual_replace_prompt = False
        self.set_zoom(1.0)
        self.draw_private(w.canvas_left)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.btn_reset.click()
        self.assertFalse(w.page_data[0]["manual"])
        self.assertFalse(w.btn_save.isEnabled())
        self.draw_private(w.canvas_left)
        self.assertTrue(w.btn_save.isEnabled())
        target = Path(self.root.name) / "reset-and-draw.pdf"
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
              patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            w.btn_save.click()
        with fitz.open(target) as result:
            self.assertEqual(result[0].get_text().strip(), "PUBLIC")
            self.assertIn("PRIVATE", result[1].get_text())

    def test_page_changes_invalidate_old_search_results_and_review_events(self):
        w = self.window
        for idx in (1, 2, 3):
            w.page_data[idx]["ocr"].append(QRectF(33, 60, 63, 21))
        w._capture_undo_state()
        w._inspection_status = "old page"
        w._inspection_candidates = [dict(page=3, geometry=[24, 40, 18, 19], source="candidate",
                                         state="pending", label="old row", fingerprint="old")]
        w.toggle_review()
        w.refresh_review()
        tree = w.review_panel.tree
        def rows():
            return [tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole) for i in range(tree.topLevelItemCount())]
        old = {row["page"]: row for row in rows() if row["source"] == "ocr"}
        w._append_search_result(("pdf", 3, (33, 60, 63, 21)), "", "PRIVATE", "", "4")
        w.review_locate(old[3])
        self.assertIsNotNone(w.canvas_left.flash_rect)
        w.set_page_view_mode(True)
        w.grid_selected_pages = {1}
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w._delete_selected_pages()
        self.assertEqual(len(w.doc), 3)
        self.assertEqual(w.search_results_list.count(), 0)
        self.assertEqual(w._inspection_candidates, [])
        self.assertFalse(w._inspection_status)
        self.assertIsNone(w.canvas_left.flash_rect)
        self.assertFalse(any(row["page"] >= 3 for row in rows()))
        current = w.current_page
        w.review_locate(old[3])
        self.assertEqual(w.current_page, current)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as confirm:
            w.review_decide(old[1], "excluded")
            confirm.assert_not_called()
        self.assertEqual(len(w.page_data[1]["ocr"]), 1)
        w.undo()
        self.assertEqual(len(w.doc), 4)
        w.review_locate(next(row for row in rows() if row["page"] == 3 and row["source"] == "ocr"))
        self.assertEqual(w.current_page, 3)

    def test_grid_mask_is_undoable_and_grid_releases_references(self):
        w = self.window
        w.manual_replace_prompt = False
        w.btn_save.setEnabled(False)
        with patch.object(SinglePageCanvas, "devicePixelRatioF", return_value=1.5):
            w.set_page_view_mode(True)
            QTest.qWait(65)
            w._refresh_visible_grid_thumbs()
            while w._grid_render_queue:
                w._process_grid_render_queue()
            canvas = w._grid_canvases[0]
            pm = canvas.pixmap()
            self.assertFalse(pm.isNull())
            self.assertAlmostEqual(pm.deviceIndependentSize().width(), 450 * canvas.zoom_scale, delta=1)
            fast = quick_thumbnail(pm, 170, canvas)
            self.assertAlmostEqual(fast.deviceIndependentSize().width(), 170, delta=1)
            self.assertAlmostEqual(fast.devicePixelRatio(), 1.5)
            previous = len(w._undo_stack)
            self.draw_private(canvas)
            self.assertTrue(w.btn_save.isEnabled())
            self.assertEqual(len(w._undo_stack), previous + 1)
            w.set_page_view_mode(False)
            self.assertTrue(canvas.pixmap().isNull())
            self.assertFalse(w._grid_pix_cache)
            self.assertFalse(canvas.rects_manual)
            self.assertEqual(len(w.page_data[0]["manual"]), 1)
            w.undo()
            self.assertFalse(w.page_data[0]["manual"])
            w.redo()
            self.assertEqual(len(w.page_data[0]["manual"]), 1)

    def test_small_pinch_from_low_fit_does_not_jump_and_coalesces(self):
        self.set_zoom(0.15)
        with patch.object(self.window, "render_view", wraps=self.window.render_view) as render:
            self.pinch(0, Qt.NativeGestureType.BeginNativeGesture)
            for _ in range(4):
                self.pinch(0.025)
            self.pinch(0, Qt.NativeGestureType.EndNativeGesture)
            self.assertAlmostEqual(self.window.zoom_level, 0.15)
            self.wait_for_preview_zoom()
            self.assertLess(self.window.zoom_level, min(ZOOM_MIN, 0.17))
            self.assertGreater(self.window.zoom_level, 0.15)
            render.assert_called_once()

    def test_bounds_do_not_cross_within_one_pinch(self):
        self.set_zoom(ZOOM_MIN + 0.001)
        self.pinch(0, Qt.NativeGestureType.BeginNativeGesture)
        self.pinch(-0.12)
        self.wait_for_preview_zoom()
        self.assertAlmostEqual(self.window.zoom_level, ZOOM_MIN)
        self.pinch(-0.12)
        self.wait_for_preview_zoom()
        self.assertFalse(self.window.page_view_mode)
        self.pinch(0, Qt.NativeGestureType.EndNativeGesture)
        self.pinch(0, Qt.NativeGestureType.BeginNativeGesture)
        self.pinch(-0.12)
        self.wait_for_preview_zoom()
        self.assertTrue(self.window.page_view_mode)

    def test_pinch_near_maximum_remains_gentle(self):
        self.set_zoom(ZOOM_MAX)
        self.pinch(-0.07)
        self.wait_for_preview_zoom()
        self.assertGreater(self.window.zoom_level, ZOOM_MAX - 0.10)
        self.assertLess(self.window.zoom_level, ZOOM_MAX)

    def test_grid_uses_accumulated_motion_and_independent_plain_scroll(self):
        self.window.set_page_view_mode(True)
        self.window.grid_columns = 3
        self.window._relayout_page_grid(fast=True)
        self.pinch(0, Qt.NativeGestureType.BeginNativeGesture)
        cols = self.window.grid_columns
        for _ in range(4):
            self.pinch(0.03)
        self.assertEqual(self.window.grid_columns, cols)
        for _ in range(5):
            self.pinch(0.03)
        self.assertEqual(self.window.grid_columns, cols - 1)
        self.wheel(pixels=-100, phase=Qt.ScrollPhase.ScrollUpdate, receiver=self.window.page_grid_scroll.viewport())
        self.assertEqual(self.window.current_page, 0)

    def test_close_cancels_grid_render_before_releasing_document(self):
        self.window.set_page_view_mode(True)
        self.window._grid_refresh_timer.start()
        self.window._grid_hq_timer.start()
        self.window.close()
        # Check cancellation before Qt releases the native children.
        self.assertIsNone(self.window.doc)
        self.assertFalse(self.window._grid_hq_timer.isActive())
        self.assertFalse(self.window._grid_refresh_timer.isActive())
        QTest.qWait(90)
        self.assertTrue(sip.isdeleted(self.window))

    def test_queued_pdf_request_cannot_delay_close_or_update_a_new_window(self):
        # Deliberately hold the UI event queue until the worker is awaiting
        # its first native operation. Closing must release it without waiting.
        self.window.search_input.setText("PUBLIC")
        self.window.start_doc_search()
        worker = self.window._search_worker
        self.assertIsNotNone(worker)
        deadline = time.monotonic()+3
        while worker._pdf_owner._pending is None and time.monotonic()<deadline:
            time.sleep(0.002)
        self.assertIsNotNone(worker._pdf_owner._pending)
        self.window.close()
        deadline = time.monotonic()+3
        while not sip.isdeleted(self.window) and time.monotonic()<deadline:
            QTest.qWait(15)
        self.assertTrue(sip.isdeleted(self.window))
        self.assertTrue(sip.isdeleted(worker))
        self.assertIsNone(self.window.doc)

    def test_toolbars_do_not_zoom_and_horizontal_input_does_not_turn(self):
        self.pinch(0.1, target=self.window.toolbar)
        self.wheel(pixels=-110, horizontal=180, phase=Qt.ScrollPhase.ScrollUpdate)
        QTest.qWait(45)
        self.assertEqual(self.window.zoom_level, 1.0)
        self.assertEqual(self.window.current_page, 0)

    def test_extraction_result_wheel_does_not_turn_source(self):
        self.window.enter_extract_mode()
        self.window._extract_segments = [[{"src_pno": 0, "y_min": 0, "y_max": 200}],
                                         [{"src_pno": 1, "y_min": 0, "y_max": 240}]]
        self.window._refresh_extract_preview()
        QTest.qWait(40)
        self.wheel(angle=-120, receiver=self.window.canvas_right)
        self.assertEqual(self.window._extract_view_page, 1)
        self.assertEqual(self.window.current_page, 0)
        self.window.exit_extract_mode()

    def test_sidebar_fit_respects_later_keyboard_wheel_and_document_changes(self):
        w = self.window
        w.toggle_search_panel()
        self.assertTrue(w._preview_fit_timer.isActive())
        w.zoom_in()
        QTest.qWait(25)
        self.assertAlmostEqual(w.zoom_level, 1.25)
        self.assertFalse(w._preview_fit_timer.isActive())
        w.toggle_search_panel()
        QTest.qWait(25)
        self.assertLess(w.zoom_level, 1.25)
        self.set_zoom(1.0)
        w.toggle_bookmark_panel()
        self.wheel(angle=120, mods=Qt.KeyboardModifier.ControlModifier)
        self.wait_for_preview_zoom()
        self.assertGreater(w.zoom_level, 1.0)
        self.assertIsNone(w._pending_fit)
        w.toggle_bookmark_panel()
        with patch.object(w, "_maybe_restore_session_draft", return_value=False):
            w._handle_dropped_files([str(self.other)])
        self.assertIsNone(w._pending_fit)
        self.assertFalse(w._preview_fit_timer.isActive())

    def test_queued_fit_does_not_move_active_selection_or_override_new_page(self):
        w = self.window
        w.toggle_search_panel()
        w.canvas_left.drawing = True
        try:
            QTest.qWait(25)
            self.assertAlmostEqual(w.zoom_level, 1.0)
        finally:
            w.canvas_left.drawing = False
        w.toggle_search_panel()
        w.change_page(1)
        QTest.qWait(25)
        self.assertEqual(w.current_page, 1)
        self.assertAlmostEqual(w.zoom_level, 1.0)
        w.set_page_view_mode(True)
        w.fit_page()
        self.assertFalse(w.page_view_mode)
        self.set_zoom(1.7)
        self.assertIsNone(w._pending_fit)

    def test_manual_full_search_selects_only_the_name_and_confirms_one_wrapped_hit(self):
        from privacyguard.ui.dialogs.manual_region_dialog import ManualRegionRedactDialog

        w = self.window
        source = Path(self.root.name) / "name.pdf"
        out = Path(self.root.name) / "name-marked.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=454, height=393)
            for y, line in enumerate(("审判人员核对当事人身份，确认双方均已收到开庭通知。原告顾予",
                                      "宁，已按约定时间到庭。双方对庭审程序均未提出异议。",
                                      "书记员顾予安负责本次记录。")):
                page.insert_text((32, 186 + 26 * y), line, fontname="china-s", fontsize=13)
            doc.save(source)
        before = source.read_bytes()
        with patch.object(w, "_maybe_restore_session_draft", return_value=False):
            w._handle_dropped_files([str(source)])
        self.set_zoom(1.0)
        w.manual_replace_prompt = True
        recognized = []

        def full_search(dialog):
            recognized.append(dialog.recognized_text)
            dialog.txt_recognized.setPlainText("顾予宁")
            dialog.cb_search_all.setChecked(True)
            dialog.input_replace.setText("某甲")
            dialog.accept()
            return dialog.result()

        from privacyguard.ui.dialogs.wrap_review_dialog import WrapReviewDialog
        with (patch.object(ManualRegionRedactDialog, "exec", full_search),
              patch.object(WrapReviewDialog, "exec", return_value=0) as review,
              patch.object(QMessageBox, "information", return_value=QMessageBox.StandardButton.Ok)):
            canvas = w.canvas_left
            QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=QPoint(382, 171))
            QTest.mouseMove(canvas, QPoint(411, 191))
            QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=QPoint(411, 191))
            deadline = time.monotonic() + 10
            while w.active_worker is not None and time.monotonic() < deadline:
                QTest.qWait(10)
            QTest.qWait(50)
        self.assertIsNone(w.active_worker)
        review.assert_called_once()
        self.assertEqual(recognized, ["顾予"])
        panel = w.review_panel
        self.assertTrue(panel.isVisible())
        tree = panel.tree
        rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount()) if not tree.topLevelItem(i).isHidden()]
        self.assertEqual(len(rows), 1)
        tree.setCurrentItem(rows[0])
        panel.action_buttons["locate"].click()
        self.assertEqual(len(canvas.flash_rect), 2)
        self.assertFalse(w.page_data[0]["manual"])

        # Deliver the same refresh the timer can send during the export's modal dialog.
        partial = out.with_name("partial.pdf")
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(partial), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "exec", side_effect=w.refresh_review) as completed,
              patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes) as warn):
            w.btn_save.click()
            self.assertIn("尚未确认", warn.call_args.args[2])
            completed.assert_called_once()
        with fitz.open(partial) as saved:
            self.assertNotIn("某甲", saved[0].get_text())
            self.assertIn("宁", saved[0].get_text())
        self.assertTrue(panel.wrap_button.isVisible())
        self.assertTrue(tree.isEnabled())
        self.assertTrue(panel.action_buttons["confirmed"].isEnabled())
        panel.action_buttons["confirmed"].click()
        self.assertEqual(len(w.page_data[0]["manual"]), 2)
        self.assertTrue(w.btn_save.isEnabled())
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(out), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok),
              patch.object(QMessageBox, "warning", side_effect=[
                  QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]) as confirm):
            w.btn_save.click()
            self.assertFalse(out.exists())
            self.assertEqual(confirm.call_args.args[1], "请核对导出范围")
            self.assertIn("已按指定文字查找", confirm.call_args.args[2])
            self.assertIn("尚未执行完整的智能扫描", confirm.call_args.args[2])
            w.btn_save.click()
            self.assertEqual(confirm.call_count, 2)
        with fitz.open(out) as result:
            text = result[0].get_text()
            self.assertEqual(text.count("某甲"), 1)
            self.assertEqual(text.count("顾予"), 1)
            self.assertIn("顾予安", text)
            self.assertIn("原告", text)
            self.assertNotIn("宁", text)
        self.assertEqual(source.read_bytes(), before)

    def test_zoomed_landscape_bottom_right_is_reachable_and_exported(self):
        w = self.window
        source = Path(self.root.name) / "landscape.pdf"
        out = Path(self.root.name) / "right-edge.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=1200, height=420)
            page.insert_text((40, 380), "PUBLIC")
            page.insert_text((1120, 380), "PRIVATE")
            doc.save(source)
        with patch.object(w, "_maybe_restore_session_draft", return_value=False):
            w._handle_dropped_files([str(source)])
        w.manual_replace_prompt = False
        self.set_zoom(ZOOM_MAX)
        canvas = w.canvas_left
        for bar in (w.scroll.verticalScrollBar(), w.scroll.horizontalScrollBar()):
            self.assertGreater(bar.maximum(), 0)
            bar.setValue(bar.maximum())
        self.app.processEvents()
        viewport = w.scroll.viewport()
        start = QPoint(round(1115 * ZOOM_MAX), round(363 * ZOOM_MAX))
        end = QPoint(round(1175 * ZOOM_MAX), round(390 * ZOOM_MAX))
        for point in (start, end):
            self.assertTrue(viewport.rect().contains(canvas.mapTo(viewport, point)))
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(canvas, end)
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=end)
        self.assertEqual(len(w.page_data[0]["manual"]), 1)
        self.assertTrue(_hit_rect(w.page_data[0]["manual"][0]).contains(QRectF(1120, 368, 45, 16)))
        w._ocr_processed_pages = {0}
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(out), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            w.save_pdf()
        with fitz.open(out) as exported:
            self.assertEqual(exported[0].get_text().strip(), "PUBLIC")
        with fitz.open(source) as original:
            self.assertIn("PRIVATE", original[0].get_text())

    def test_page_scroll_then_deliberate_turn_without_momentum_skip(self):
        self.set_zoom(1.7)
        bar = self.window.scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 100)
        bar.setValue(20)
        self.wheel(pixels=0, phase=Qt.ScrollPhase.ScrollBegin, receiver=self.window.canvas_left)
        self.wheel(pixels=-30, phase=Qt.ScrollPhase.ScrollUpdate, receiver=self.window.canvas_left)
        self.assertGreater(bar.value(), 20)
        self.assertEqual(self.window.current_page, 0)
        bar.setValue(bar.maximum())
        self.wheel(pixels=-15, phase=Qt.ScrollPhase.ScrollUpdate)
        self.wheel(pixels=-110, phase=Qt.ScrollPhase.ScrollMomentum)
        self.assertEqual(self.window.current_page, 0)
        self.wheel(pixels=-80, phase=Qt.ScrollPhase.ScrollUpdate)
        self.assertEqual(self.window.current_page, 1)
        bar.setValue(bar.maximum())
        self.wheel(pixels=-200, phase=Qt.ScrollPhase.ScrollUpdate)
        self.wheel(pixels=-200, phase=Qt.ScrollPhase.ScrollMomentum)
        self.assertEqual(self.window.current_page, 1)
        self.wheel(pixels=0, phase=Qt.ScrollPhase.ScrollBegin)
        self.wheel(pixels=-95, phase=Qt.ScrollPhase.ScrollUpdate)
        self.assertEqual(self.window.current_page, 2)

    def test_mouse_steps_ctrl_zoom_and_shift_remain_when_edge_turn_off(self):
        canvas = self.window.canvas_left
        self.window.pdf_navigation = PdfNavigationPreferences(wheel="gentle", edge="off")
        bar = self.window.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.wheel(angle=-120, receiver=canvas)
        self.assertEqual(self.window.current_page, 0)
        self.wheel(angle=120, mods=Qt.KeyboardModifier.ControlModifier, receiver=canvas)
        self.wait_for_preview_zoom()
        self.assertAlmostEqual(self.window.zoom_level, 1.05)
        self.wheel(angle=-120, mods=Qt.KeyboardModifier.ShiftModifier, receiver=canvas)
        self.assertEqual(self.window.current_page, 1)
        self.window.pdf_navigation = PdfNavigationPreferences()
        bar.setValue(bar.minimum())
        self.wheel(angle=120, receiver=canvas)
        QTest.qWait(40)
        self.assertEqual(self.window.current_page, 0)
        self.assertEqual(bar.value(), bar.maximum())
        bar.setMaximum(bar.maximum() + 48)
        self.assertEqual(bar.value(), bar.maximum())
        bar.triggerAction(QAbstractSlider.SliderAction.SliderSingleStepSub)
        bar.setMaximum(bar.maximum() + 48)
        self.assertLess(bar.value(), bar.maximum())

    def test_windows_preserves_whole_mouse_notches_and_ctrl_zoom(self):
        self.window._pdf_navigation_platform = "win32"
        bar = self.window.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.wheel(angle=-120)
        self.assertEqual(self.window.current_page, 1)
        bar.setValue(bar.maximum())
        self.wheel(angle=-120)
        self.assertEqual(self.window.current_page, 2)
        self.pinch(0.10)
        self.wheel(angle=120, mods=Qt.KeyboardModifier.MetaModifier)
        self.assertFalse(self.window._preview_zoom_timer.isActive())
        self.assertAlmostEqual(self.window.zoom_level, 1.0)
        self.wheel(angle=40, mods=Qt.KeyboardModifier.ControlModifier)
        self.wheel(angle=40, mods=Qt.KeyboardModifier.ControlModifier)
        self.wheel(angle=40, mods=Qt.KeyboardModifier.ControlModifier)
        self.wait_for_preview_zoom()
        self.assertAlmostEqual(self.window.zoom_level, 1.10)
        self.assertEqual(self.window.current_page, 2)

    def test_windows_fractional_wheel_accumulates_and_cannot_cascade(self):
        self.window._pdf_navigation_platform = "win32"
        bar = self.window.scroll.verticalScrollBar()
        clock = SimpleNamespace(now=1.0)
        timer = SimpleNamespace(monotonic=lambda: clock.now)
        with patch("privacyguard.ui.mixins.pdf_navigation_mixin.time", timer):
            bar.setValue(bar.maximum())
            for _ in range(6):
                self.wheel(angle=-40)
            self.assertEqual(self.window.current_page, 0)
            self.wheel(angle=-40)
            self.assertEqual(self.window.current_page, 1)
            bar.setValue(bar.maximum())
            self.wheel(angle=-120)
            self.wheel(angle=-40)
            self.assertEqual(self.window.current_page, 1)
            clock.now += 1.0
            self.wheel(angle=-120)
            self.assertEqual(self.window.current_page, 2)

    def test_drawing_and_stale_zoom_are_ignored_and_mask_export_is_unchanged(self):
        source = self.path.read_bytes()
        area = self.window.doc[0].search_for("PRIVATE")[0]
        rect = QRectF(area.x0, area.y0, area.width, area.height)
        self.window.page_data[0]["manual"].append(rect)
        self.window.canvas_left.drawing = True
        self.pinch(0.1)
        self.wheel(angle=-120, mods=Qt.KeyboardModifier.ShiftModifier)
        QTest.qWait(45)
        self.assertAlmostEqual(self.window.zoom_level, 1.0)
        self.assertEqual(self.window.current_page, 0)
        self.window.canvas_left.drawing = False
        self.pinch(0.1)
        self.wait_for_preview_zoom()
        self.assertGreater(self.window.zoom_level, 1.0)
        self.assertEqual(self.window.page_data[0]["manual"], [rect])
        self.assertEqual(self.window.canvas_left.zoom_scale, self.window.zoom_level)
        out = Path(self.root.name) / "masked.pdf"
        self.window._ocr_processed_pages = {0, 1, 2, 3}
        with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(out), "PDF Files (*.pdf)")),
              patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Ok)):
            self.window.save_pdf()
        with fitz.open(out) as output:
            self.assertEqual(output[0].get_text().strip(), "PUBLIC")
        self.assertEqual(self.path.read_bytes(), source)
        self.set_zoom(ZOOM_MAX)
        self.pinch(0.13)
        self.wait_for_preview_zoom()
        self.assertEqual(self.window.zoom_level, ZOOM_MAX)
        self.pinch(0.1)
        with patch.object(self.window, "_maybe_restore_session_draft", return_value=False):
            self.window._handle_dropped_files([str(self.other)])
        zoom = self.window.zoom_level
        QTest.qWait(60)
        self.assertAlmostEqual(self.window.zoom_level, zoom)
