# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""cp123: 右侧浮动工具栏。上、下边缘可拖动，按钮支持键盘和窄屏。"""
from PyQt6.QtCore import QEvent, QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import QFrame, QLabel, QStyle, QToolButton, QVBoxLayout, QWidget

from privacyguard.utils.app_paths import resource_root
from theme import Theme


def _style():
    t = Theme.LIGHT
    return f"""
        QFrame#extractSidePanel {{
            background: {t['surface']}; border: 1px solid {t['outline']}; border-radius: 12px;
        }}
        QFrame#extractSidePanel QLabel {{
            color: {t['primary']}; background: transparent; font-size: 11px;
            font-weight: 600; padding: 0; border: none;
        }}
        QFrame#extractSidePanel QToolButton {{
            background: transparent; color: {t['text']}; font-size: 12px;
            font-weight: 500; border: 1px solid transparent; border-radius: 7px; padding: 0;
        }}
        QFrame#extractSidePanel QToolButton#extractExport {{
            background: {t['hover']}; color: {t['primary']}; font-weight: 600;
        }}
        QFrame#extractSidePanel QToolButton:hover {{ background: {t['hover']}; }}
        QFrame#extractSidePanel QToolButton#extractDelete:hover {{
            background: {t['danger_soft']}; color: {t['danger']};
        }}
        QFrame#extractSidePanel QToolButton:pressed,
        QFrame#extractSidePanel QToolButton#extractExport:hover {{
            background: {t['pressed']};
        }}
        QFrame#extractSidePanel QToolButton:focus {{ border-color: {t['primary']}; }}
        QFrame#extractSidePanel QToolButton:disabled {{
            background: transparent; color: {t['text_secondary']};
        }}
    """


class ExtractSidePanel(QFrame):
    """cp123: 八个操作均经主窗原信号入口执行，不直接接触文档。"""

    new_page_clicked = pyqtSignal()
    export_clicked = pyqtSignal()
    delete_clicked = pyqtSignal()
    move_up_clicked = pyqtSignal()
    move_down_clicked = pyqtSignal()
    replace_clicked = pyqtSignal()
    prev_page_clicked = pyqtSignal()
    next_page_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("extractSidePanel")
        self.setFixedWidth(64)
        self.setMouseTracking(True)
        self._drag_offset = None
        self._last_floating_pos = None
        self._stage = None
        self._buttons = []
        self._stack = QVBoxLayout(self)
        self._stack.setContentsMargins(6, 14, 6, 14)
        self._stack.setSpacing(2)
        self.page_label = self._label()
        self.btn_new_page = self._button(
            "新页", "page_extract_new.svg", "另起一个结果页（后续片段拼到新页）", self.new_page_clicked)
        self.btn_export = self._button(
            "导出", "page_extract_export.svg", "导出提取结果（保存原文，不含本次遮罩和导出密码）",
            self.export_clicked)
        self.btn_export.setObjectName("extractExport")
        self.btn_delete = self._button(
            "删除", "page_extract_delete.svg", "删除选中片段", self.delete_clicked)
        self.btn_delete.setObjectName("extractDelete")
        self.btn_move_up = self._button(
            "上移", "page_extract_up.svg", "上移选中片段", self.move_up_clicked)
        self.btn_move_down = self._button(
            "下移", "page_extract_down.svg", "下移选中片段", self.move_down_clicked)
        self.btn_replace = self._button(
            "替换", "page_extract_replace.svg", "重新提取替换选中片段", self.replace_clicked)
        self.btn_prev_page = self._button(
            "上页", QStyle.StandardPixmap.SP_ArrowLeft, "上一结果页", self.prev_page_clicked)
        self.btn_next_page = self._button(
            "下页", QStyle.StandardPixmap.SP_ArrowRight, "下一结果页", self.next_page_clicked)
        self.target_label = self._label()
        self._cancel = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._cancel.activated.connect(self.replace_clicked.emit)
        self.setStyleSheet(_style())
        self.update_result(0, 1, 0, None, None)

    def _label(self):
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setFixedSize(50, 18)
        self._stack.addWidget(label)
        return label

    def _button(self, name, image, tooltip, signal):
        btn = QToolButton()
        btn.setText(name)
        icon = (QIcon(str(resource_root() / "assets" / "icons" / image))
                if isinstance(image, str) else self.style().standardIcon(image))
        btn.setIcon(icon)
        btn.setToolTip(tooltip)
        btn.setAccessibleName(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        btn.clicked.connect(signal.emit)
        self._stack.addWidget(btn)
        self._buttons.append(btn)
        return btn

    def update_result(self, index, total, count, selected, target):
        """索引为零基。翻看早先拼接的结果时仍展示真正的目标页。"""
        replacing = target is not None
        self.btn_prev_page.setEnabled(index > 0)
        self.btn_next_page.setEnabled(index + 1 < total)
        self.btn_new_page.setEnabled(not replacing)
        self.btn_delete.setEnabled(selected is not None)
        self.btn_move_up.setEnabled(selected is not None and selected > 0)
        self.btn_move_down.setEnabled(selected is not None and selected + 1 < count)
        self.btn_replace.setEnabled(selected is not None or replacing)
        self.btn_replace.setText("取消" if replacing else "替换")
        tip = "取消替换（Esc）" if replacing else "重新提取替换选中片段"
        self.btn_replace.setToolTip(tip)
        self.btn_replace.setAccessibleName(tip)
        self._replacing = replacing
        self._cancel.setEnabled(self.isVisible() and replacing)
        number = f"{index + 1}/{total}"
        self.page_label.setText(number if len(number) <= 7 else f"第{index + 1}页")
        self.page_label.setToolTip(f"正在查看结果页 {index + 1}，共 {total} 页。空白页不参与导出。")
        self.target_label.setText(f"替换 {target[0]+1}" if replacing else f"追加 {total}")
        hint = (f"正在替换结果页 {target[0]+1} 第 {target[1]+1} 片" if replacing
                else f"下一片将追加到结果页 {total}")
        self.target_label.setToolTip(hint)
        self.target_label.setAccessibleName(hint)

    # === cp124/cp125/cp126: 可拖动浮动面板 ===

    def _is_in_edge_zone(self, pos):
        """cp126: 仅上下边缘允许拖动，不抢占按钮事件。"""
        return pos.y() < 14 or pos.y() >= self.height() - 14

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setPen(QColor(Theme.LIGHT["outline"]))
            for y in (6, 9, self.height()-10, self.height()-7):
                painter.drawLine(19, y, self.width() - 20, y)

    def mousePressEvent(self, event):
        """cp126: 仅在上下边缘空白区域按下才开始拖动。"""
        if event.button() == Qt.MouseButton.LeftButton:
            if self._is_in_edge_zone(event.position().toPoint()):
                self._drag_offset = event.position().toPoint()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """拖动面板 / 动态切换光标。"""
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = self.mapToParent(event.position().toPoint()) - self._drag_offset
            parent = self.parent()
            if parent is not None:
                pw, ph = parent.width(), parent.height()
                new_x = max(0, min(new_pos.x(), pw - self.width()))
                new_y = max(0, min(new_pos.y(), ph - self.height()))
                self.move(new_x, new_y)
                self._last_floating_pos = self.pos()
            else:
                self.move(new_pos)
            event.accept()
            return
        # cp126: 未拖动时根据是否在边缘区域动态切换光标
        if not event.buttons():
            if self._is_in_edge_zone(event.position().toPoint()):
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """释放结束拖动。"""
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def show_as_floating(self, parent_widget, initial_pos=None, *, stage=None):
        """cp124: 脱离画布布局。v40.1.2 使用 centralWidget，重算全部按钮高度。"""
        if self.parent() is not parent_widget:
            self.setParent(parent_widget)
        self._stage = stage if isinstance(stage, QWidget) and parent_widget.isAncestorOf(stage) else parent_widget
        # cp125: 手动拖动过才记忆位置。未移动过的面板在窗口缩放后继续靠右。
        self._last_floating_pos = self._last_floating_pos or initial_pos
        self.show()
        self.raise_()

    def showEvent(self, event):
        # 父窗口最小化后恢复时也要重新接收大小变化。
        if self._stage is not None:
            self._stage.installEventFilter(self)
            self._place()
        self._cancel.setEnabled(self._replacing)
        super().showEvent(event)

    def hideEvent(self, event):
        if self._stage is not None:
            self._stage.removeEventFilter(self)
        self._drag_offset = None
        self._cancel.setEnabled(False)
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if watched is self._stage and event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self._place()
        return super().eventFilter(watched, event)

    def _place(self):
        """cp127: 预留操作栏空间，矮窗先压缩间距，再只显示文字。"""
        stage = self._stage
        origin = stage.mapTo(self.parentWidget(), QPoint())
        area = QRect(origin, stage.size()).adjusted(0, 6, 0, -6)
        # 保留拖动手柄和两行页码，按真实工作区高度排布，避免遮住顶部导出。
        overhead = 2 * self.frameWidth() + 28 + self._stack.spacing() * 9 + self.page_label.height() * 2
        height = max(22, min(48, (area.height() - overhead) // len(self._buttons)))
        style = Qt.ToolButtonStyle
        icon = max(14, min(19, height - 23))
        for btn in self._buttons:
            btn.setFixedSize(50, height)
            btn.setIconSize(QSize(icon, icon))
            btn.setToolButtonStyle(style.ToolButtonTextUnderIcon if height >= 37 else style.ToolButtonTextOnly)
        self._stack.activate()
        self.setFixedHeight(self._stack.sizeHint().height())
        pos = self._last_floating_pos or QPoint(area.right() - self.width() - 15, area.top() + 18)
        self.move(max(area.left(), min(area.right() - self.width() + 1, pos.x())),
                  max(area.top(), min(area.bottom() - self.height() + 1, pos.y())))
