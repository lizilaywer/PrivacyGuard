# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Native home-page layout, guarded file pickers and workbench sizing."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from PyQt6.QtCore import QEvent, QPoint, QRect, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QFrame, QLabel, QScrollArea, QWidget

from privacyguard.ui.panels.home_page import HomePage
from privacyguard.utils.toolbar_geometry import fit_window_minimum, make_room_for_growth


class TestHomePage(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["mint-home-test"])

    def setUp(self):
        self.view = QScrollArea()
        self.view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setWidgetResizable(True)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.page = HomePage(self.view.viewport(), QLabel("开源许可 GPL-3.0"), QLabel("© 2026 汪立"))
        self.view.setWidget(self.page)
        self.view.show()
        self.resize(1170, 682)

    def resize(self, width, height):
        self.view.resize(width, height)
        for _ in range(4):
            self.app.processEvents()

    def tearDown(self):
        self.view.close()
        self.view.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_resize_roundtrips_keep_actions_and_art_inside(self):
        page = self.page
        for width, height in ((1170, 682), (940, 590), (806, 500), (780, 580), (730, 500),
                              (690, 480), (550, 360), (550, 679), (568, 360), (730, 360),
                              (1760, 1030), (2460, 1370), (1300, 900), (550, 360), (1170, 682)):
            with self.subTest(width=width, height=height):
                self.resize(width, height)
                self.assertLessEqual(page.width(), self.view.viewport().width())
                self.assertEqual(self.view.horizontalScrollBar().maximum(), 0)
                if width >= 940 and height >= 590:
                    self.assertEqual(self.view.verticalScrollBar().maximum(), 0)
                if page.art.isVisible():
                    self.assertTrue(page.art.parentWidget().rect().contains(page.art.geometry()))
                    self.assertFalse(page.art.icon.isNull())
                for line in page.lines:
                    self.assertFalse(line.isWindow())
                buttons = [page.open_button, *page.tools, page.manual, page.feedback, page.account, page.donate]
                bounds = []
                for button in buttons:
                    self.assertTrue(button.isVisible() and button.isEnabled())
                    rect = QRect(button.mapTo(page, QPoint()), button.size())
                    self.assertTrue(page.rect().contains(rect))
                    self.assertFalse(any(b.intersects(rect) for b in bounds))
                    bounds.append(rect)
                for label in page.findChildren(QLabel):
                    if label.isVisible():
                        self.assertGreaterEqual(label.width(), label.minimumSizeHint().width(), label.text())
                for tool in page.tools:
                    self.assertGreaterEqual(tool.height(), tool.layout().minimumSize().height())
                    self.assertGreaterEqual(tool.width(), tool.layout().minimumSize().width())

    def test_pickers_emit_once_and_preserve_image_order(self):
        page, files = self.page, []
        page.filesChosen.connect(files.append)
        with patch.object(QFileDialog, "getOpenFileName", side_effect=[
                ("test.pdf", ""), ("示例.docx", ""), ("", "")]) as one, patch.object(
                QFileDialog, "getOpenFileNames", side_effect=[(["2.png", "1.jpg"], ""), ([], "")]) as many:
            for index in (0, 1, 3, 0, 3):
                QTest.mouseClick(page.tools[index], Qt.MouseButton.LeftButton)
        self.assertEqual(files, [["test.pdf"], ["示例.docx"], ["2.png", "1.jpg"]])
        self.assertIn("*.pdf", one.call_args_list[0].args[-1])
        self.assertIn("*.doc", one.call_args_list[1].args[-1])
        self.assertIn("*.tiff", many.call_args.args[-1])

    def test_high_zoom_can_scroll_to_both_codes_without_losing_their_edges(self):
        # 800 physical pixels at 300%, minus the desktop window border.
        page = self.page
        for width in (550, 300, 247, 320, 247, 550):
            with self.subTest(width=width):
                self.resize(width, 240)
                viewport = self.view.viewport()
                self.assertEqual(self.view.horizontalScrollBar().maximum(), 0)
                for control in (page.manual, page.feedback, page.open_button, *page.tools,
                                page.account, page.donate):
                    self.view.ensureWidgetVisible(control, 1, 1)
                    self.app.processEvents()
                    bounds = QRect(control.mapTo(viewport, QPoint()), control.size())
                    self.assertTrue(viewport.rect().contains(bounds), control.objectName())

    def test_keyboard_still_dispatches_once_after_relayout(self):
        page, received = self.page, []
        page.manualRequested.connect(lambda: received.append("manual"))
        page.feedbackRequested.connect(lambda: received.append("feedback"))
        page.batchRequested.connect(lambda: received.append("batch"))
        for width in (550, 1240, 805, 915):
            self.resize(width, 540)
            for button in (page.manual, page.feedback, page.tools[2]):
                QTest.keyClick(button, Qt.Key.Key_Space)
        self.assertEqual(received, ["manual", "feedback", "batch"] * 4)

    def test_minimums_reset_on_screen_and_mode_change(self):
        win = QWidget()
        win._base_min_window_width = 1120
        win._base_min_window_height = 600
        screen = SimpleNamespace(availableGeometry=lambda: QRect(-710, 0, 710, 405))
        fit_window_minimum(win, idle=True, screen=screen)
        self.assertLessEqual(win.minimumWidth(), 690)
        self.assertLessEqual(win.minimumHeight(), 350)
        fit_window_minimum(win, idle=False, screen=screen)
        self.assertLessEqual(win.minimumWidth(), 690)
        self.assertLessEqual(win.minimumHeight(), 350)
        screen.availableGeometry = lambda: QRect(0, 0, 1920, 1080)
        fit_window_minimum(win, idle=False, screen=screen)
        self.assertEqual((win.minimumWidth(), win.minimumHeight()), (1120, 600))
        fit_window_minimum(win, idle=True, screen=screen)
        self.assertLessEqual(win.minimumWidth(), 550)

    def test_document_growth_near_bottom_right_and_negative_screen(self):
        for x in (0, -1024):
            with self.subTest(origin=x):
                bounds = QRect(x, -40, 1024, 557)
                screen = SimpleNamespace(availableGeometry=lambda: bounds)
                moves = []
                win = SimpleNamespace(
                    isVisible=lambda: True, isMaximized=lambda: False, isFullScreen=lambda: False,
                    isMinimized=lambda: False, width=lambda: 550, height=lambda: 360,
                    frameGeometry=lambda: QRect(x + 458, 117, 566, 400),
                    move=lambda a, b: moves.append((a, b)),
                )
                make_room_for_growth(win, 550, 360, screen)
                self.assertFalse(moves)
                make_room_for_growth(win, 1004, 501, screen)
                self.assertEqual(moves, [(x + 4, -24)])
