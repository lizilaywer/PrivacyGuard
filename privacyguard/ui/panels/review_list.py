# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""复核标题和清单。沿用 QDockWidget 交互和 QTreeWidget 行模型，只按可见行绘制。"""
from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QStyle, QStyledItemDelegate, QToolButton

from privacyguard.ui.sky_icons import icon
from theme import Theme


def title_bar(dock, panel):
    bar = QFrame(dock)
    bar.setObjectName("reviewTitle")
    layout = QHBoxLayout(bar)
    layout.setContentsMargins(18, 13, 13, 10)
    layout.setSpacing(3)
    title = QLabel("脱敏复核")
    title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    layout.addWidget(title, 1)
    actions = (("filter", "筛选来源或图片框", panel.toggle_filter),
               ("win", "浮动或停靠复核栏", lambda: dock.setFloating(not dock.isFloating())),
               ("x", "关闭复核栏", dock.close))
    for symbol, text, action in actions:
        button = QToolButton()
        button.setIcon(icon(symbol))
        button.setIconSize(QSize(18, 18))
        button.setAccessibleName(text)
        button.setToolTip(text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(30, 30)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.clicked.connect(action)
        layout.addWidget(button)
    t = Theme.LIGHT
    bar.setStyleSheet(f"""
        QFrame#reviewTitle {{background: {t['surface']}; border: none;}}
        #reviewTitle QLabel {{font-size: 18px; font-weight: 700; color: {t['text']}; background: transparent;}}
        #reviewTitle QToolButton {{border: 1px solid transparent; background: transparent; border-radius: 6px;}}
        #reviewTitle QToolButton:hover {{background: {t['hover']};}}
        #reviewTitle QToolButton:focus {{border-color: {t['primary']};}}
    """)
    return bar


def state_label(row):
    if row.get("source") == "_pending":
        return "待确认"
    return {"pending": "待复核", "confirmed": "已确认", "excluded": "已排除",
            "checked": "已扫描", "unchecked": "未扫描", "stale": "已失效"}.get(row.get("state"), "待复核")


def parts(row):
    """只显示原有的概括标签，保留位置、来源、分段和风险提示。"""
    raw = row.get("label", "")
    first, _, tail = raw.partition(" · ")
    title = tail or first
    subtitle = first if tail else ""
    source = row.get("source")
    if " · " in title:
        title, _, extra = title.partition(" · ")
        if source == "_pending" and title in ("关联待确认", "跨行待确认", "水印补读", "增强补读", "补读跨行"):
            title, extra = extra, title
        subtitle += " · " + extra
    elif tail:
        sub = {"ocr": "自动识别", "manual": "手工标记", "rule": "规则",
               "_pending": "候选位置", "candidate": "本页补查"}.get(source)
        if sub and sub != title:
            subtitle += " · " + sub
    symbol = {"manual": "mask", "status": "file", "rule": "list"}.get(source, "scan")
    for label, key in (("跨行", "wrap"), ("签", "pen"), ("印", "stamp"), ("身份证", "id"),
                       ("手机", "phone"), ("电话", "phone"), ("姓名", "user"), ("二维码", "qr")):
        if label in raw:
            symbol = key
            break
    return title, subtitle, symbol


def colors(row):
    t = Theme.LIGHT
    if row.get("source") in ("_pending", "candidate") or row.get("state") == "stale":
        return t["warning_soft"], t["warning"]
    if row.get("state") == "excluded" or row.get("source") == "status":
        return t["background"], t["secondary"]
    return t["hover"], t["primary"]


class ReviewDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(166, 63 if self.parent().width() > 275 else 52)

    @staticmethod
    def _write(p, rect, text, color, size, bold=False, center=False):
        font = QFont(p.font())
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor(color))
        flags = Qt.AlignmentFlag.AlignCenter if center else Qt.AlignmentFlag.AlignVCenter
        p.drawText(rect, flags, QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideRight, rect.width()))

    def paint(self, painter, option, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        if not row or index.column():
            return
        t = Theme.LIGHT
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        state, box = option.state, option.rect
        x, cy = box.left(), box.center().y()
        if state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            painter.fillRect(box, QColor(t["hover"] if state & QStyle.StateFlag.State_Selected else t["background"]))
        if state & QStyle.StateFlag.State_HasFocus:
            painter.setPen(QColor(t["primary"]))
            painter.drawRoundedRect(box.adjusted(0, 0, -1, -1), 6, 6)
        painter.setPen(QColor(t["border"]))
        painter.drawLine(box.bottomLeft(), box.bottomRight())
        painter.setPen(Qt.PenStyle.NoPen)
        bg, fg = colors(row)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(QRect(x+5, cy-16, 32, 32), 8, 8)
        badge = QRect(box.right() - 62, cy-12, 58, 24)
        painter.drawRoundedRect(badge, 6, 6)
        title, subtitle, symbol = parts(row)
        icon(symbol, fg).paint(painter, x + 12, cy-9, 18, 18)
        self._write(painter, badge, state_label(row), fg, 12, True, True)
        self._write(painter, QRect(x+46, cy-21, box.width()-113, 21), title, t["text"], 13, True)
        self._write(painter, QRect(x+46, cy, box.width()-113, 21), subtitle, t["secondary"], 12)
        painter.restore()


class ReviewImage(QLabel):
    """保留候选图分辨率。拖窄复核栏时完整呈现原图，不裁去橙框。"""

    def paintEvent(self, event):
        preview = self.pixmap()
        if preview.isNull():
            return super().paintEvent(event)
        area = self.contentsRect().adjusted(4, 4, -4, -4)
        target = preview.deviceIndependentSize().toSize()
        if target.width() <= area.width() and target.height() <= area.height():
            return super().paintEvent(event)
        QFrame.paintEvent(self, event)
        target.scale(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        box = QRect(0, 0, target.width(), target.height())
        box.moveCenter(area.center())
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(box, preview)
