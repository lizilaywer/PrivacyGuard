# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""手动框选脱敏弹窗（从 main.py 提取）。

cp65: 识别文字（可编辑）+ 可选全文遮罩 + 替换文本。
"""

from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QPlainTextEdit,
    QCheckBox, QLineEdit, QApplication,
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QSizePolicy
from theme import Theme
from .form_chrome import form, action, label
from privacyguard.ui.sky_icons import icon
from PyQt6 import sip  # cp118: QTimer 回调守卫，防 modal 关闭后访问已删除控件


class ManualRegionRedactDialog(QDialog):
    """cp65: 手动框选脱敏弹窗：识别文字（可编辑）+ 可选全文遮罩 + 替换文本。

    开关"手动框选时输入替换文本"勾选时弹出：
    - 上方：OCR/文字层识别出的框选区域文字，可编辑修改
    - 右侧复选框（默认不勾选）：根据已识别的文字查找全文并遮罩
    - 下方：替换文本（与原有逻辑一致，留空=纯遮罩；若勾选全文遮罩，
      所有被遮罩区域同样叠加该文本）
    """

    def __init__(self, parent=None, recognized_text="", disable_search_all=False):
        """cp128: disable_search_all=True 时禁用并隐藏"全文遮罩"复选框（提取模式下用）。"""
        super().__init__(parent)
        self.setWindowTitle("手动框选脱敏")
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.WindowTitleHint |
            Qt.WindowType.WindowCloseButtonHint
        )
        # cp65: 用户点"纯遮罩"时跳过全文遮罩并强制空替换文本。
        self.pure_mask_only = False
        t = Theme.LIGHT
        layout, footer, _, _ = form(self, "pen", 634, 606, f"""
            #regionPreview {{ background: #F8FAFE; border: 1px solid {t['border']}; border-radius: 10px; }}
            #matchStrip {{ background: #F4F7FC; border-radius: 8px; }}
            #beforeWord {{ padding: 4px 7px; color: #7B4909; background: #FFE8B5; border-radius: 5px; }}
            #afterWord {{ padding: 4px 7px; color: {t['primary']}; background: #E1EDFF; border-radius: 5px; }}
        """)
        layout.setSpacing(14)
        layout.setContentsMargins(25, 24, 25, 12)
        self.preview = label("", "regionPreview")
        self.preview.setFixedHeight(92)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.preview.hide()
        layout.addWidget(self.preview)
        self._add_text_tools(layout)
        self.txt_recognized = QPlainTextEdit()
        self.txt_recognized.setAccessibleName("识别到的文字（可编辑修改）")
        self.txt_recognized.setPlainText(recognized_text or "")
        self.txt_recognized.setPlaceholderText("未识别到文字，可手动输入用于全文查找")
        self.txt_recognized.setFixedHeight(65)
        layout.addWidget(self.txt_recognized)
        self.cb_search_all = QCheckBox("根据已识别的文字查找全文并遮罩")
        # cp128: 提取模式下禁用全文遮罩（避免对原文档搜索造成逻辑混乱）
        self.cb_search_all.setDisabled(disable_search_all)
        self.cb_search_all.setVisible(not disable_search_all)
        self.cb_search_all.setToolTip("提取模式下不可用（全文遮罩作用于原文档）" if disable_search_all else
                                      "勾选后，以上方文字为一个整体，在整个 PDF 查找并遮罩。")
        layout.addWidget(self.cb_search_all)
        layout.addWidget(label("替换文本", "formSubtitle"))
        self.input_replace = QLineEdit()
        self.input_replace.setAccessibleName("替换文本")
        self.input_replace.setMinimumHeight(37)
        self.input_replace.setPlaceholderText("输入遮罩后叠加的替换文本（留空=纯遮罩）")
        layout.addWidget(self.input_replace)
        self._add_match_strip(layout)
        self.hint = label("", wrap=True)
        self.hint.setProperty("pgRole", "hint")
        layout.addWidget(self.hint)
        layout.addStretch()

        # cp65: 最左端"纯遮罩"按钮只做纯遮罩（清空替换文本 + 关闭全文遮罩）。
        self.btn_pure_mask = action("仅遮当前框", self._accept_pure_mask, role="link")
        self.btn_pure_mask.setObjectName("manualRegionPureMask")
        self.btn_pure_mask.setToolTip("本次只遮罩框选区域，不叠加替换文本、不做全文遮罩")
        footer.addWidget(self.btn_pure_mask)
        footer.addStretch()
        btn_cancel = action("取消", self.reject, width=78)
        btn_cancel.setObjectName("manualRegionCancel")
        footer.addWidget(btn_cancel)
        self.btn_ok = action("确定", self.accept, role="primary", width=102)
        self.btn_ok.setObjectName("manualRegionOk")
        self.btn_ok.setDefault(True)
        footer.addWidget(self.btn_ok)
        self.cb_search_all.toggled.connect(self._refresh_mode)
        self.input_replace.textChanged.connect(self._refresh_words)
        self.txt_recognized.textChanged.connect(self._refresh_words)
        self._refresh_mode()
        self.txt_recognized.setFocus()

    def _add_text_tools(self, layout):
        # cp74: 识别文字框小工具：去空白 / 复制 / 清空。
        row = QHBoxLayout()
        row.addWidget(label("识别到的文字", "formSubtitle"))
        row.addStretch()
        self.btn_strip_blank = action("去空白", self._strip_whitespace, role="link")
        self.btn_strip_blank.setToolTip("去除识别文字中的所有空白（空格/制表符/换行）")
        self.btn_copy_text = action("复制", self._copy_text, "copy", "link")
        self.btn_copy_text.setToolTip("复制识别框里的全部文字")
        self.btn_clear_text = action("清空", self._clear_text, role="danger")
        self.btn_clear_text.setToolTip("清空识别框里的全部文字")
        for item in (self.btn_strip_blank, self.btn_copy_text, self.btn_clear_text):
            item.setMinimumHeight(28)
            item.setObjectName("manualRegionMiniBtn")
            row.addWidget(item)
        layout.addLayout(row)

    def _add_match_strip(self, layout):
        from PyQt6.QtWidgets import QFrame
        strip = QFrame()
        strip.setObjectName("matchStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(14, 10, 14, 10)
        self.scope = label("")
        self.scope.setProperty("pgRole", "hint")
        row.addWidget(self.scope)
        self.before = label("", "beforeWord")
        self.after = label("", "afterWord")
        row.addWidget(self.before)
        arrow = label("")
        arrow.setPixmap(icon("arrow").pixmap(17, 17))
        row.addWidget(arrow)
        row.addWidget(self.after)
        row.addStretch()
        layout.addWidget(strip)

    def _refresh_mode(self):
        whole = self.search_whole_doc
        self.btn_ok.setText("查找并遮罩全文" if whole else "确定")
        self.btn_ok.setMinimumWidth(154 if whole else 102)
        self.btn_ok.setIcon(icon("search" if whole else "check", Theme.LIGHT["surface"]))
        self.hint.setText("全文按整体查找，每处只叠加一次替换文本。扫描件会自动逐页 OCR，耗时与智能扫描相当。"
                          if whole else "仅处理当前框选区域。留空时只遮罩，不叠加替换文本。")
        self._refresh_words()

    def _refresh_words(self):
        self.scope.setText(("整词替换" if self.replacement_text else "全文遮罩") if self.search_whole_doc else "当前框选")
        self.before.setText(self._short(self.recognized_text or ("未输入文字" if self.search_whole_doc else "框选区域")))
        self.after.setText(self._short(self.replacement_text or "仅遮罩"))

    def _short(self, text):
        return self.fontMetrics().elidedText(" ".join(text.split()), Qt.TextElideMode.ElideRight, 116)

    def set_region_preview(self, window, page_index, rect, reading_turn=0):
        """只重画当前页的现有画布及其遮罩。无同页画布时不显示预览。"""
        self.preview.clear()
        self.preview.hide()
        canvases = ((getattr(window, "_grid_canvases", None) or {}).get(page_index),
                    getattr(window, "canvas_left", None), getattr(window, "canvas_right", None))
        for canvas in canvases:
            if canvas is None or sip.isdeleted(canvas) or not canvas.isVisible():
                continue
            if canvas.page_index != page_index or canvas.pixmap().isNull():
                continue
            selected = canvas.pdf_to_screen(rect).normalized()
            if selected.isEmpty():
                continue
            width, height = min(558, max(250, self.width() - 70)), 76
            ratio = self.devicePixelRatioF()
            pixmap = QPixmap(round(width * ratio), round(height * ratio))
            pixmap.setDevicePixelRatio(ratio)
            pixmap.fill(QColor("white"))
            painter = QPainter(pixmap)
            try:
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.translate(width / 2, height / 2)
                turn = int(reading_turn or 0) % 360
                painter.rotate(-turn)
                w, h = selected.width(), selected.height()
                if turn % 180:
                    w, h = h, w
                scale = min(3.0, (width - 18) / w, 32 / h if w > h else (height - 18) / h)
                painter.scale(scale, scale)
                painter.translate(-selected.center())
                canvas.paint_content(painter)
                painter.setPen(QPen(QColor("#D8860A"), 2 / scale))
                painter.setBrush(QColor(255, 210, 87, 48))
                painter.drawRect(selected)
            finally:
                painter.end()
            self.preview.setPixmap(pixmap)
            self.preview.show()
            return

    def done(self, result):
        self.preview.clear()
        super().done(result)

    def _strip_whitespace(self):
        """cp74: 去除识别文字中的所有空白（空格/制表符/换行等）。"""
        import re as _re
        text = self.txt_recognized.toPlainText()
        cleaned = _re.sub(r"\s+", "", text)
        self.txt_recognized.setPlainText(cleaned)

    def _copy_text(self):
        """cp74: 复制识别框里的全部文字到剪贴板。"""
        text = self.txt_recognized.toPlainText()
        QApplication.clipboard().setText(text)
        self.btn_copy_text.setText("已复制")
        # cp118: QTimer 回调加 sip 守卫——modal 对话框在 1200ms 内关闭时，
        # btn_copy_text 的 C++ 对象可能已被销毁，直接访问会抛 RuntimeError（被 excepthook 捕获）
        def _restore_text():
            try:
                if sip.isdeleted(self.btn_copy_text):
                    return
            except Exception:
                return
            self.btn_copy_text.setText("复制")
        QTimer.singleShot(1200, _restore_text)

    def _clear_text(self):
        """清空识别框里的全部文字。"""
        self.txt_recognized.clear()

    def _accept_pure_mask(self):
        """cp65: 点"纯遮罩"按钮——接受对话框，但强制走纯遮罩路径。

        强制：清空替换文本、取消全文遮罩、置 pure_mask_only 标志。
        调用方据此跳过全文遮罩并使用空替换文本（仅遮罩框选区域）。
        """
        self.pure_mask_only = True
        self.input_replace.clear()
        self.cb_search_all.setChecked(False)
        self.accept()

    @property
    def recognized_text(self):
        return self.txt_recognized.toPlainText().strip()

    @property
    def search_whole_doc(self):
        return self.cb_search_all.isChecked()

    @property
    def replacement_text(self):
        return self.input_replace.text().strip()
