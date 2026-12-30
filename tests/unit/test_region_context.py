# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""清风蓝复核、提取和截去提示的界面边界。合成数据，不打开用户文档。"""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import fitz
from PyQt6.QtCore import QMargins, QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QScrollArea, QWidget

from privacyguard.ui.panels.crop_preview import CropPreview
from privacyguard.ui.panels.redaction_review_panel import RedactionReviewPanel
from privacyguard.ui.panels.region_context import RegionContext
from privacyguard.ui.pdf_preview import render_page
from privacyguard.ui.widgets import SinglePageCanvas


class RegionUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["region-ui-tests"])

    def setUp(self):
        self.doc = fitz.open()
        self.page = self.doc.new_page(width=216, height=310)
        self.page.insert_text((24, 52), "TEST")
        self.addCleanup(self.doc.close)
        self.window = QMainWindow()
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.addCleanup(self.window.close)

    def test_report_details_keep_both_labels_and_do_not_dismiss_the_result(self):
        from PyQt6.QtWidgets import QMessageBox, QTextEdit
        from privacyguard.ui.office_style import set_report_details, shell_rules
        box = QMessageBox()
        self.addCleanup(box.deleteLater)
        box.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        box.setStyleSheet(shell_rules())
        box.setText("已保存")
        set_report_details(box, "第 1 页")
        save = box.addButton("导出报告", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.show()
        self.app.processEvents()
        button = next(b for b in box.buttons() if b.text() == "显示详细信息")
        for state in (True, False):
            button.click()
            self.app.processEvents()
            self.assertTrue(box.isVisible() and save.isEnabled())
            self.assertEqual(box.findChild(QTextEdit).isVisible(), state)
            self.assertEqual(button.text(), "收起详细信息" if state else "显示详细信息")
            self.assertGreaterEqual(button.width(), button.fontMetrics().horizontalAdvance(button.text()) + 16)
        box.close()

    def test_review_preserves_filters_preview_scope_and_pending_decisions(self):
        panel = RedactionReviewPanel()
        self.window.setCentralWidget(panel)
        self.window.resize(360, 720)
        self.window.show()
        rows = [
            dict(page=0, source="status", state="unchecked", label="第 1 页 · 未扫描"),
            dict(page=0, source="_pending", state="pending", label="第 1 页 · 跨行待确认 · 姓名",
                 geometry=[20, 38, 38, 15], needs_preview=True, choice_key="one"),
            dict(page=0, source="ocr", state="excluded", label="第 1 页 · 已排除位置"),
            dict(page=0, source="manual", state="confirmed", label="第 1 页 · 手工标记"),
        ]
        panel.set_rows(rows, "尚未执行完整的智能扫描。")
        self.app.processEvents()
        locate, decide = Mock(), Mock()
        panel.locate.connect(locate)
        panel.decide.connect(decide)
        panel.next_pending.click()
        locate.assert_called_once_with(rows[1])
        panel.preview_parts(self.page, [rows[1]["geometry"]], key=(0, "one"))
        self.assertEqual(panel.preview_key, (0, "one"))
        self.assertTrue(panel.detail.isVisible())
        self.window.resize(284, 365)
        self.app.processEvents()
        self.assertFalse(panel.detail.grab().isNull())
        panel.tabs[3].click()
        self.assertIsNone(panel.preview_key)
        self.assertTrue(panel.detail.isHidden())
        self.assertTrue(panel.detail.pixmap().isNull())
        self.assertFalse(panel.action_buttons["confirmed"].isEnabled())
        panel.tree.setCurrentItem(panel.tree.topLevelItem(2))
        self.assertTrue(panel.action_buttons["restore"].isEnabled())
        panel.tabs[6].click()
        self.assertEqual([not panel.tree.topLevelItem(i).isHidden() for i in range(4)], [False]*3+[True])
        panel.next_pending.click()
        self.assertEqual(panel.filter.currentIndex(), 4)
        self.assertTrue(panel.action_buttons["confirmed"].isEnabled())
        self.assertEqual(locate.call_count, 2)
        panel.preview_parts(self.page, [rows[1]["geometry"]], key=(0, "one"))
        panel.hide()
        self.assertIsNone(panel.preview_key)
        decide.assert_not_called()

    def _desk(self):
        desk = SimpleNamespace(scroll=QScrollArea(), doc=self.doc, current_page=0, _extract_active=False)
        self.window.setCentralWidget(desk.scroll)
        area = QWidget()
        desk.canvas_layout = QHBoxLayout(area)
        desk.canvas_left = SinglePageCanvas()
        desk.canvas_right = SinglePageCanvas()
        for c in (desk.canvas_left, desk.canvas_right):
            desk.canvas_layout.addWidget(c)
            c.update_content(render_page(self.page, 1.0, c), 1.0, [], [])
        desk.scroll.setWidgetResizable(True)
        desk.scroll.setWidget(area)
        desk.crop_preview = CropPreview(desk.canvas_left, desk.scroll)
        self.addCleanup(desk.crop_preview.close)
        desk.crop_preview.setParent(self.window)
        desk.scroll.setViewportMargins(2, 3, 4, 5)
        desk.region_context = RegionContext(desk)
        self.window.resize(1030, 720)
        self.window.show()
        return desk

    def test_headers_restore_viewport_and_leave_drag_coordinates_unchanged(self):
        desk = self._desk()
        desk._extract_active = True
        desk.canvas_left.vertical_select_mode = True
        hit = {"src_pno": 0, "y_min": 22., "y_max": 89.}
        desk._extract_segments = [[hit], []]
        desk._extract_view_page = 0
        desk._extract_replace_target = None
        desk._selected_segment = lambda: (0, 0, hit)
        desk._change_view_page = Mock()
        ctx = desk.region_context
        ctx.refresh()
        selected = Mock()
        desk.canvas_left.vertical_region_selected.connect(selected)
        self.app.processEvents()
        self.assertIn("第 1 页", ctx.source_hint)
        self.assertIn("结果页 2", ctx.target.text())
        self.assertFalse(ctx.prev.isEnabled())
        ctx.next.click()
        desk._change_view_page.assert_called_once_with(1)
        canvas = desk.canvas_left
        self.assertEqual(canvas.width(), canvas.sizeHint().width())
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=QPoint(8, 22))
        QTest.mouseMove(canvas, QPoint(16, 89))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=QPoint(16, 89))
        selected.assert_called_once_with(0, 22.0, 89.0)
        desk._extract_replace_target = (0, 0)
        self.window.resize(720, 430)
        self.app.processEvents()
        self.assertTrue(ctx.warning.isVisible())
        self.assertIn("导出密码", ctx.warning.text())
        self.assertIn("Esc", ctx.target.text())
        self.assertFalse(ctx.warning.geometry().intersects(desk.scroll.viewport().geometry()))
        self.window.resize(440, 410)
        self.app.processEvents()
        self.assertTrue(ctx.right.rect().contains(ctx.next.geometry()))
        self.assertTrue(ctx.right.rect().contains(ctx.prev.geometry()))
        self.assertFalse(ctx.warning.geometry().intersects(ctx.target.geometry()))
        desk._extract_active = False
        ctx.refresh()
        self.assertTrue(ctx.warning.isHidden())
        self.assertEqual(desk.scroll.viewportMargins(), QMargins(2, 3, 4, 5))
        self.assertEqual(desk.canvas_layout.stretch(0), 0)
        desk.crop_preview.set_active(True)
        self.assertTrue(ctx.left.isVisible())
        self.assertTrue(ctx.right.isHidden())
        self.assertEqual(ctx.source_hint, "")
        desk.crop_preview.set_active(False)
        self.assertEqual(desk.scroll.viewportMargins(), QMargins(2, 3, 4, 5))
