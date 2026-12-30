# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""清风蓝。统一颜色、交互状态与语义角色。布局由调用者决定。"""

import sys
from functools import lru_cache

from theme import Theme


@lru_cache(maxsize=48)
def button_rules(selector="QPushButton", role="secondary"):
    """为单个选择器生成同尺寸的按钮状态，焦点/按下时不挤动布局。"""
    t = Theme.LIGHT
    # cp61 保留 Windows 圆角，另绘键盘焦点。成功色仅用于完成状态。
    palette = {
        "primary": ("primary", "surface", "primary", "primary_hover", "primary_pressed", "text"),
        "secondary": ("surface", "text", "border", "hover", "pressed", "primary"),
        "quiet": ("surface", "text", "surface", "hover", "pressed", "primary"),
        "emphasis": ("hover", "primary_pressed", "soft_border", "pressed", "soft_border", "primary"),
        "danger": ("surface", "danger", "border", "danger_soft", "danger_soft", "danger"),
    }
    bg, fg, edge, hover, down, focus = (t[k] for k in palette[role])
    return f"""
        {selector} {{
            outline: none; border: 1px solid {edge}; border-radius: {Theme.BUTTON_RADIUS}px;
            background-color: {bg}; color: {fg}; font-weight: 600;
        }}
        {selector}:hover:enabled {{ background-color: {hover}; border-color: {focus}; }}
        {selector}:pressed:enabled {{ background-color: {down}; border-color: {focus}; }}
        {selector}:focus:enabled {{ border-color: {focus}; }}
        {selector}:checked:enabled {{
            background-color: {t['pressed']}; color: {t['primary_pressed']}; border-color: {t['primary']};
        }}
        {selector}:checked:focus:enabled {{ border-color: {t['text']}; }}
        {selector}:disabled {{ color: {t['text_secondary']}; background-color: {t['disabled']}; border-color: {t['border']}; }}
    """


@lru_cache(maxsize=1)
def action_rules():
    return (button_rules() + button_rules('QPushButton[pgRole="primary"]', 'primary')
            + button_rules('QPushButton[pgRole="emphasis"]', 'emphasis')
            + button_rules('QPushButton[pgRole="danger"]', 'danger'))


@lru_cache(maxsize=1)
def progress_rules():
    t = Theme.LIGHT
    return f"""
        QProgressBar {{ background: {t['disabled']}; border: 1px solid {t['border']};
            border-radius: 5px; color: {t['text']}; font-size: 12px;
            font-weight: 600; text-align: center; }}
        QProgressBar::chunk {{ background: #99BDFF; border-radius: 4px; }}
    """


@lru_cache(maxsize=1)
def shell_rules():
    """主窗的菜单、消息和进度，不改系统文件选择器。"""
    t = Theme.LIGHT
    return f"""
        QMenu {{ background: {t['surface']}; color: {t['text']};
            border: 1px solid {t['border']}; padding: 4px; }}
        QMenu::item {{ padding: 6px 22px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {t['hover']}; color: {t['primary_pressed']}; }}
        QMenu::item:disabled {{ color: {t['text_secondary']}; background: {t['disabled']}; }}
        QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 6px; }}
        QMessageBox, QProgressDialog, QInputDialog {{ background: {t['surface']}; color: {t['text']}; }}
        QMessageBox QPushButton, QProgressDialog QPushButton, QInputDialog QPushButton {{
            padding: 5px 12px; min-width: 52px;
        }}
    """ + "".join(button_rules(k + " QPushButton") for k in
                  ("QMessageBox", "QProgressDialog", "QInputDialog")) + progress_rules()


@lru_cache(maxsize=1)
def office_rules():
    t = Theme.LIGHT
    family = "'Microsoft YaHei UI', 'Microsoft YaHei', sans-serif" if sys.platform == "win32" else Theme.FONT_FAMILY
    return f"""
        QWidget {{ font-family: {family}; font-size: 13px; color: {t['text']};
            selection-color: {t['surface']}; selection-background-color: {t['primary']}; }}
        QDialog {{ background: {t['surface']}; }}
        QLabel {{ background: transparent; }}
        QLabel[pgRole="hint"] {{ color: {t['text_secondary']}; font-size: 12px; }}
        QPushButton {{ padding: 6px 10px; }}
        QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
            background: {t['surface']}; border: 1px solid {t['outline']}; border-radius: 6px; padding: 5px 7px;
        }}
        QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
        QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {t['primary']}; }}
        QLineEdit:disabled, QComboBox:disabled, QTextEdit:disabled {{
            background: {t['disabled']}; color: {t['text_secondary']};
        }}
        QTableWidget, QListWidget, QTreeWidget {{ background: {t['surface']};
            border: 1px solid {t['border']}; border-radius: 7px; gridline-color: {t['border']}; }}
        QHeaderView::section {{ background: {t['info_bar']}; color: {t['text_secondary']};
            border: none; border-bottom: 1px solid {t['border']}; padding: 5px; }}
        QTreeWidget::item, QListWidget::item {{ padding: 3px; }}
        QTreeWidget::item:selected, QListWidget::item:selected {{ background: {t['hover']}; color: {t['primary_pressed']}; }}
    """ + action_rules() + progress_rules()


def apply_office_style(widget):
    widget.setStyleSheet(office_rules())

def fit_dialog(dialog, width, height):
    """按所在屏幕可用逻辑尺寸放置初始窗口，保留系统标题栏和边框。"""
    screen = dialog.parentWidget().screen() if dialog.parentWidget() else dialog.screen()
    if screen:
        area = screen.availableGeometry()
        width = min(width, max(300, area.width() - 24))
        height = min(height, max(210, area.height() - 52))
    dialog.resize(width, height)


def set_report_details(box, report):
    """保留 Qt 原生详情展开与复制行为，避免固定窄按钮截断系统翻译。"""
    from PyQt6.QtWidgets import QMessageBox, QTextEdit
    existing = tuple(box.buttons())
    box.setDetailedText(report)
    for button in box.buttons():
        if button in existing or box.buttonRole(button) != QMessageBox.ButtonRole.ActionRole:
            continue
        button.ensurePolished()
        width = button.fontMetrics().horizontalAdvance("显示详细信息") + 8
        button.setStyleSheet(f"QPushButton {{min-width:{width}px; padding:5px 8px;}}")
        button.setText("显示详细信息")

        def reflect():
            details = box.findChild(QTextEdit)
            button.setText("收起详细信息" if details and details.isVisibleTo(box) else "显示详细信息")

        button.clicked.connect(reflect)
        break
