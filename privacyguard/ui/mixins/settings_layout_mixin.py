# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""按文档类型切换设置页，长内容在当前类别内滚动。"""

from PyQt6.QtCore import Qt, QRectF, QSize
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QFrame, QVBoxLayout, QListWidget, QListWidgetItem,
                             QPushButton, QWidget)

from theme import Theme
from privacyguard.ui.sky_icons import icon


class DetectionExample(QWidget):
    """只用内置样字示意滑块方向，不读取当前文档或启动 OCR。"""

    def __init__(self, slider):
        super().__init__()
        self.slider = slider
        self.setFixedHeight(148)
        self.slider.valueChanged.connect(self.update_example)

    def update_example(self, _):
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(Theme.LIGHT["border"]))
        painter.setBrush(QColor(Theme.LIGHT["info_bar"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        font = self.font()
        font.setPixelSize(28)
        painter.setFont(font)
        painter.setPen(QColor(Theme.LIGHT["text"]))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "证据材料清单")
        extent = painter.fontMetrics().horizontalAdvance("材料")
        scale = max(0.2, min(2, 1 - self.slider.value() / 100))
        region = QRectF(0, 0, (extent + 8) * scale, 42 * scale)
        region.moveCenter(QRectF(self.rect()).center())
        painter.setPen(QPen(QColor("#DF9225"), 2))
        painter.setBrush(QColor(255, 194, 62, 46))
        painter.drawRoundedRect(region, 4, 4)
        painter.end()


def settings_rules():
    t = Theme.LIGHT
    return f"""
        #settingsSidebar {{ background: #F6F9FD; border: none; border-right: 1px solid {t['border']}; }}
        #settingsNav {{ background: transparent; border: none; outline: none; }}
        #settingsNav::item {{
            background: transparent; color: {t['text']}; padding: 5px 8px; margin: 2px 0;
            border: 1px solid transparent; border-radius: 8px;
        }}
        #settingsNav::item:hover {{ background: {t['hover']}; }}
        #settingsNav::item:selected {{ background: #E5EFFF; color: {t['primary']}; }}
        #settingsNav::item:selected:focus {{ border-color: {t['primary']}; }}
        #settingsSectionTitle {{ font-size: 15px; font-weight: 700; }}
        #settingsFieldNote, #settingsSectionLead {{ color: {t['text_secondary']}; font-size: 12px; }}
        #settingsSectionSummary {{ color: {t['primary_pressed']}; font-size: 12px; }}
        #settingsFieldDivider {{ border: none; background: {t['border']}; }}
        QSlider::groove:horizontal {{ height: 5px; background: {t['border']}; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {t['primary']}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {t['primary']}; width: 16px; margin: -6px 0; border-radius: 8px; }}
        QSlider::handle:horizontal:focus {{ border: 2px solid {t['text']}; }}
    """


class SettingsLayoutMixin:
    """依赖 SettingsDialog 的 checks、config、分类页及保存/清理入口。"""

    def _build_settings_shell(self):
        from privacyguard.ui.dialogs.form_chrome import action, form
        width = self.config.get("app.window.dialog_settings_width", 550) if self.config else 550
        height = self.config.get("app.window.dialog_settings_height", 700) if self.config else 700
        if (width, height) == (550, 700):
            width, height = 860, 618
        layout, footer, content, self.content_scroll = form(
            self, "gear", max(620, min(width, 1180)), max(400, min(height, 900)), settings_rules())
        self.content_widget = self.content_scroll.widget()
        layout.setContentsMargins(28, 24, 28, 20)
        self.settings_sidebar = QFrame()
        self.settings_sidebar.setObjectName("settingsSidebar")
        sidebar = QVBoxLayout(self.settings_sidebar)
        sidebar.setContentsMargins(12, 14, 12, 12)
        self.settings_nav = QListWidget()
        self.settings_nav.setObjectName("settingsNav")
        self.settings_nav.setAccessibleName("设置分类")
        self.settings_nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.settings_nav.setIconSize(QSize(17, 17))
        for glyph, name in (("sliders", "通用规则"), ("tag", "自定义关键词"), ("scan", "扫描与微调"),
                            ("fit", "OCR 检测框"), ("panels", "浏览与手势")):
            item = QListWidgetItem(icon(glyph), name)
            item.setData(Qt.ItemDataRole.UserRole, glyph)
            self.settings_nav.addItem(item)
        sidebar.addWidget(self.settings_nav)
        content.insertWidget(0, self.settings_sidebar)
        # cp88/cp90: 清理使用痕迹（含草稿/临时文件/预览缓存/日志）
        clean = action("清理使用痕迹", self._open_trace_clean, "trash", "link")
        clean.setToolTip("清理本应用在本机留下的使用痕迹（脱敏草稿/临时文件/预览缓存/日志）")
        footer.addWidget(clean)
        footer.addStretch()
        self.btn_settings_cancel = action("取消", self.reject, width=80)
        self.btn_settings_save = action("保存设置", self.save_settings, "check", "primary", width=110)
        footer.addWidget(self.btn_settings_cancel)
        footer.addWidget(self.btn_settings_save)

    def _show_settings_page(self, row):
        if not 0 <= row < len(self._settings_sections):
            return
        for i, page in enumerate(self._settings_sections):
            page.setVisible(i == row)
            item = self.settings_nav.item(i)
            glyph = item.data(Qt.ItemDataRole.UserRole)
            item.setIcon(icon(glyph, Theme.LIGHT["primary" if i == row else "text"]))
            for button in page.findChildren(QPushButton):
                button.setAutoDefault(False)
        self._refresh_settings_layout_density()
        self.content_widget.layout().activate()
        self.content_scroll.verticalScrollBar().setValue(0)
        self.content_scroll.horizontalScrollBar().setValue(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_settings_layout_density()

    def _refresh_settings_layout_density(self):
        if not hasattr(self, "_settings_sections"):
            return
        narrow = self.width() < 720
        self.settings_sidebar.setFixedWidth(165 if narrow else 180)
        direction = self.keyword_options.Direction
        self.keyword_options.setDirection(direction.TopToBottom if self.width() < 565 else direction.LeftToRight)
        pad = 14 if narrow else 28
        self.content_widget.layout().setContentsMargins(pad, 25, pad, 20)
        count = 3 if self.width() >= 760 else 2 if self.width() >= 585 else 1
        if getattr(self, "_rule_columns", None) == count:
            return
        self._rule_columns = count
        for i, cb in enumerate(self.checks.values()):
            self.rules_grid.removeWidget(cb)
            self.rules_grid.addWidget(cb, i // count, i % count)
        for i in range(3):
            self.rules_grid.setColumnStretch(i, int(i < count))

    @staticmethod
    def _page():
        page = QFrame()
        page.setObjectName("settingsSectionCard")
        layout = QVBoxLayout(page)
        layout.setSpacing(15)
        layout.setContentsMargins(0, 0, 0, 0)
        return page, layout

    @staticmethod
    def _create_settings_divider():
        line = QFrame()
        line.setObjectName("settingsFieldDivider")
        line.setFixedHeight(1)
        return line
