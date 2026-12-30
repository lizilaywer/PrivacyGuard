# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Offline home-page codes, rendered from the same local image at both sizes."""
from hashlib import sha256

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QDialog, QLabel, QPushButton, QVBoxLayout, QWidget

from privacyguard.ui.office_style import button_rules
from privacyguard.utils.app_paths import resource_root
from theme import Theme


# Review the destination before changing a pinned asset. Never fall back to
# another code or a file from the caller's current working directory.
_CODES = {
    "wx": ("池州有个汪律师", "微信扫一扫，关注公众号",
           "741ad861d63675f7ded4ab7749846b966ae7e7a80a5f89a1e78d32b0c6ba3d62"),
    "donate": ("汪立的微信赞赏码", "打赏完全自愿，软件免费使用",
               "ad18e716d1e18a80dff9114ebeb8efe93a56c394b69b108709b9e7ac604dd01c"),
}


def _load_code(kind):
    expected = _CODES[kind][2]
    try:
        with (resource_root() / "assets" / f"{kind}_qrcode.png").open("rb") as source:
            data = source.read(256 * 1024)
    except OSError:
        return QPixmap()
    pixmap = QPixmap()
    # The original wx_qrcode.png is JPEG data. Let Qt sniff the verified bytes.
    if sha256(data).hexdigest() != expected or not pixmap.loadFromData(data):
        return QPixmap()
    # Only the white code area of the 1213 px donation poster. No resampling
    # until paint time, including when moving to a screen with another DPR.
    return pixmap.copy(358, 195, 496, 496) if kind == "donate" else pixmap


def _pixel_width(source_width, side, ratio):
    # The 258 px public-account image has 37 modules plus a 3-module
    # margin on each side. Keep module edges on physical pixels.
    if source_width == 258 and side * ratio >= 94:
        return int((side * ratio - 8) // 43) * 43
    return max(1, round((side - 12) * ratio))


def _paint_code(widget, pixmap, *, highlight=False):
    with QPainter(widget) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(Theme.LIGHT["primary"]), 2) if highlight else Qt.PenStyle.NoPen)
        painter.setBrush(Qt.GlobalColor.white)
        painter.drawRoundedRect(widget.rect().adjusted(1, 1, -1, -1), 9, 9)
        if pixmap.isNull():
            painter.setPen(QColor(Theme.LIGHT["text_secondary"]))
            painter.drawText(widget.rect(), Qt.AlignmentFlag.AlignCenter, "二维码\n暂不可用")
            return
        ratio = widget.devicePixelRatioF()
        side = min(widget.width(), widget.height())
        pixels = _pixel_width(pixmap.width(), side, ratio)
        scaled = pixmap.scaledToWidth(pixels, Qt.TransformationMode.SmoothTransformation)
        scaled.setDevicePixelRatio(ratio)
        painter.drawPixmap(round((widget.width() - pixels / ratio) / 2),
                           round((widget.height() - pixels / ratio) / 2), scaled)


class _CodeImage(QWidget):
    def __init__(self, pixmap):
        super().__init__()
        self.setObjectName("homeQrImage")
        self._pixmap = pixmap

    def paintEvent(self, event):
        _paint_code(self, self._pixmap)


class HomeQrDialog(QDialog):
    """View a single code with a bounded footprint on the active screen."""

    def __init__(self, kind, pixmap, parent):
        super().__init__(parent)
        self.setObjectName("homeQrDialog")
        self.setWindowTitle("微信公众号" if kind == "wx" else "微信打赏")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet(button_rules("QPushButton#homeQrClose", "primary") + """
            QDialog#homeQrDialog { background:%(surface)s; }
            QLabel { background:transparent; color:%(text_secondary)s; font-size:14px; }
            QLabel#homeQrTitle { color:%(text)s; font-size:18px; font-weight:bold; }
            QPushButton#homeQrClose { font-size:14px; padding:0; }
        """ % Theme.LIGHT)
        title, hint, _ = _CODES[kind]
        caption = QLabel(title)
        caption.setObjectName("homeQrTitle")
        code = _CodeImage(pixmap)
        code.setAccessibleName(title)
        description = QLabel(hint)
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        close = QPushButton("关闭")
        close.setObjectName("homeQrClose")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFixedSize(112, 36)
        close.setDefault(True)
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(caption, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(code, 1)
        layout.addWidget(description)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignCenter)
        self._fit(parent.screen())

    def _fit(self, screen):
        if screen is not None:
            area = screen.availableGeometry()
            compact = area.height() < 400
            margin = 6 if compact else 16
            self.layout().setContentsMargins(margin, margin, margin, margin)
            self.layout().setSpacing(3 if compact else 8)
            self.setFixedSize(min(352, max(180, area.width() - 36)), min(444, max(190, area.height() - 52)))

    def open(self):
        super().open()
        self.windowHandle().screenChanged.connect(self._fit)


class HomeQrButton(QAbstractButton):
    """A keyboard-accessible preview. The caller chooses the logical square size."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self._kind = kind
        self._pixmap = _load_code(kind)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        available = not self._pixmap.isNull()
        self.setEnabled(available)
        self.setCursor(Qt.CursorShape.PointingHandCursor if available else Qt.CursorShape.ArrowCursor)
        action = "点击放大" if available else "暂不可用"
        self.setAccessibleName(f"{_CODES[kind][0]} · {action}")
        self.setToolTip(self.accessibleName())
        self.clicked.connect(self._enlarge)

    def sizeHint(self):
        return QSize(140, 140)

    def paintEvent(self, event):
        _paint_code(self, self._pixmap, highlight=self.hasFocus() or self.underMouse())

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
            event.accept()
        else:
            super().keyPressEvent(event)

    def _enlarge(self):
        if self._pixmap.isNull() or any(d.isVisible() for d in self.findChildren(HomeQrDialog)):
            return
        HomeQrDialog(self._kind, self._pixmap, self).open()
