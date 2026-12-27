# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Keyboard, visible scope, and synthetic preview checks for the wrap dialog."""
import unittest

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QPushButton, QScrollArea

from privacyguard.ui.dialogs.wrap_review_dialog import WrapReviewDialog


class TestWrapReviewDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["wrap-review-test"])

    def setUp(self):
        self.pic = QPixmap(218, 148)
        self.pic.fill(Qt.GlobalColor.white)

    def _open(self, count=2, **kwargs):
        previews = [(page, self.pic) for page in (1, 7)[:count]]
        dialog = WrapReviewDialog(None, previews, 3, **kwargs)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_only_explicit_confirmation_accepts_two_previews(self):
        dialog = self._open()
        self.assertEqual(dialog.findChild(QLabel, "wrapTitle").text(), "已遮住 3 处，另有 2 处跨行待确认")
        self.assertEqual(len(dialog.findChildren(QLabel, "wrapPreview")), 2)
        captions = [label.text() for label in dialog.findChildren(QLabel, "wrapCaption")]
        self.assertIn("第 1 页", captions[0])
        self.assertIn("第 7 页", captions[1])
        confirm = dialog.findChild(QPushButton, "wrapConfirm")
        self.assertEqual(confirm.text(), "同时遮住这 2 处")
        QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)

    def test_unseen_candidates_never_count_towards_confirmation(self):
        dialog = self._open(1, remaining=10)
        self.assertIn("10 处", dialog.findChild(QLabel, "wrapRemaining").text())
        self.assertEqual(dialog.findChild(QPushButton, "wrapConfirm").text(), "遮住这 1 处")
        QTest.mouseClick(dialog.findChild(QPushButton, "wrapIndividual"), Qt.MouseButton.LeftButton)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)

    def test_enter_escape_and_close_never_accept(self):
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape, None):
            with self.subTest(key=key):
                dialog = self._open()
                confirm = dialog.findChild(QPushButton, "wrapConfirm")
                self.assertFalse(confirm.isDefault())
                if key:
                    confirm.setFocus()
                    QTest.keyClick(confirm, key)
                else:
                    dialog.close()
                self.assertFalse(dialog.isVisible())
                self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)

    def test_notice_is_plain_text_and_actions_remain_reachable(self):
        notice = "<b>注意</b>\n" + "请核对其余图片边界。\n" * 250
        dialog = self._open(notice=notice, remaining=3)
        label = dialog.findChild(QLabel, "wrapNotice")
        self.assertEqual(label.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(label.text(), notice)
        area = dialog.findChild(QScrollArea)
        self.assertGreater(area.verticalScrollBar().maximum(), 0)
        area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
        for button in dialog.findChildren(QPushButton):
            self.assertFalse(area.isAncestorOf(button))
            self.assertTrue(dialog.rect().contains(button.geometry()))

    def test_missing_or_excess_previews_refused(self):
        for previews in ([], [(1, self.pic)] * 3, [(1, QPixmap())], [(1, None)], [(0, self.pic)]):
            with self.assertRaises(ValueError):
                WrapReviewDialog(None, previews, 0)
