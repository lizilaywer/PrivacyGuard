# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Verify the two local QR resources, thumbnail geometry and keyboard flow."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEvent, QRect, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from privacyguard.ui.dialogs import home_qr
from privacyguard.ui.dialogs.home_qr import HomeQrButton, HomeQrDialog


ASSETS = Path(__file__).resolve().parents[2] / "assets"


class TestHomeQr(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["home-qr-test"])

    def test_original_resources_and_full_square_donation_code(self):
        for kind in ("wx", "donate"):
            with self.subTest(kind=kind):
                original = QPixmap(str(ASSETS / f"{kind}_qrcode.png"))
                expected = original if kind == "wx" else original.copy(358, 195, 496, 496)
                actual = home_qr._load_code(kind)
                self.assertFalse(actual.isNull())
                self.assertEqual(actual.toImage(), expected.toImage())

    def test_swapped_or_invalid_bundle_resources_do_not_fall_back_to_cwd(self):
        with TemporaryDirectory() as tmp, patch.object(sys, "_MEIPASS", tmp, create=True):
            assets = Path(tmp) / "assets"
            assets.mkdir()
            target = assets / "donate_qrcode.png"
            for data in (None, b"corrupt", (ASSETS / "wx_qrcode.png").read_bytes()):
                if data is not None:
                    target.write_bytes(data)
                button = HomeQrButton("donate")
                self.assertFalse(button.isEnabled())
                self.assertIn("暂不可用", button.accessibleName())
                self.assertFalse(button.grab().isNull())
                button.click()
                self.assertFalse(button.findChildren(HomeQrDialog))
            (assets / "wx_qrcode.png").write_bytes((ASSETS / "wx_qrcode.png").read_bytes())
            self.assertTrue(HomeQrButton("wx").isEnabled())

    def test_code_grid_stays_inside_button_at_fractional_scale(self):
        for ratio in (1, 1.25, 1.5, 1.75, 2, 2.5, 3):
            for side in (94, 96, 110, 112, 120, 128, 140, 146, 320):
                width = home_qr._pixel_width(258, side, ratio)
                self.assertEqual(width % 43, 0)
                self.assertGreaterEqual(width, 86)
                self.assertLessEqual(width, side * ratio - 8)
                self.assertEqual(home_qr._pixel_width(496, side, ratio), round((side - 12) * ratio))

    def test_mouse_keyboard_and_close_reuse_image_but_release_dialog(self):
        for kind, title in (("wx", "池州有个汪律师"), ("donate", "汪立的微信赞赏码")):
            button = HomeQrButton(kind)
            button.setFixedSize(126, 126)
            self.addCleanup(button.close)
            button.show()
            self.app.processEvents()
            with patch.object(home_qr, "_load_code") as reload:
                for key in (None, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    with self.subTest(kind=kind, key=key):
                        if key is None:
                            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                        else:
                            QTest.keyClick(button, key)
                        self.app.processEvents()
                        dialog = button.findChild(HomeQrDialog)
                        self.assertIsNotNone(dialog)
                        self.assertTrue(dialog.isVisible())
                        self.assertEqual(dialog.findChild(QLabel, "homeQrTitle").text(), title)
                        image = dialog.findChild(QWidget, "homeQrImage")
                        self.assertEqual(image._pixmap.cacheKey(), button._pixmap.cacheKey())
                        button.click()
                        self.assertEqual(len(button.findChildren(HomeQrDialog)), 1)
                        if key is None:
                            QTest.mouseClick(dialog.findChild(QPushButton), Qt.MouseButton.LeftButton)
                        else:
                            QTest.keyClick(dialog, Qt.Key.Key_Escape)
                        self.app.sendPostedEvents(dialog, QEvent.Type.DeferredDelete)
                        self.assertEqual(button.findChildren(HomeQrDialog), [])
                reload.assert_not_called()

    def test_enlargement_fits_a_smaller_screen_and_returns_to_large_size(self):
        button = HomeQrButton("donate")
        dialog = HomeQrDialog("donate", button._pixmap, button)
        screen = Mock()
        for width, height in ((2560, 1440), (640, 340), (300, 280), (1280, 720)):
            screen.availableGeometry.return_value = QRect(-width, 0, width, height)
            dialog._fit(screen)
            dialog.layout().activate()
            self.assertLess(dialog.width(), width)
            self.assertLess(dialog.height(), height)
            image = dialog.findChild(QWidget, "homeQrImage")
            close = dialog.findChild(QPushButton)
            self.assertGreaterEqual(min(image.width(), image.height()), 100)
            self.assertTrue(dialog.rect().contains(close.geometry()))
            self.assertFalse(image.geometry().intersects(close.geometry()))
        self.assertGreater(image.height(), 260)
