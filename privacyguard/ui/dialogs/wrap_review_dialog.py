# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Let users verify one or two wrapped matches before applying their masks."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from privacyguard.ui.office_style import apply_office_style
from privacyguard.ui.sky_icons import icon
from .dialog_chrome import heading


def _label(layout, text, name):
    label = QLabel()
    label.setObjectName(name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setText(text)
    layout.addWidget(label)


class WrapReviewDialog(QDialog):
    """Accepted applies only the supplied previews, never the unseen remainder."""

    def __init__(self, parent, previews, applied, *, remaining=0, notice=""):
        super().__init__(parent)
        count = len(previews)
        if not 1 <= count <= 2 or any(page < 1 or not pic or pic.isNull() for page, pic in previews):
            raise ValueError("需要一至两处有效的跨行预览。")

        self.setWindowTitle("跨行复核")
        apply_office_style(self)
        self.setStyleSheet(self.styleSheet() + """
            QDialog, QScrollArea, QWidget#wrapBody { background: white; }
            QLabel { font-size: 14px; color: #465973; background: transparent; }
            QLabel#wrapTitle { font-size: 15px; font-weight: 600; color: #142c50; }
            QLabel#wrapHint { font-size: 13px; color: #245096; background: #EAF1FF;
                border-radius: 9px; padding: 11px 14px; }
            QLabel#wrapNotice, QLabel#wrapRemaining { color: #864508; }
            QFrame#wrapCard { background: #ffffff; border: 1px solid #dae4f1; border-radius: 10px; }
            QLabel#wrapCaption { font-size: 13px; color: #243b56; font-weight: 600; }
            QPushButton { font-size: 14px; padding: 8px 14px; }
        """)
        area = (parent or self).screen().availableGeometry()
        width = min(704, area.width() - 36)
        margin = 24 if width >= 540 else 12
        outer = QVBoxLayout(self)
        vertical = 12 if area.height() < 500 else 18
        outer.setContentsMargins(margin, vertical, margin, vertical)
        outer.setSpacing(12 if area.height() < 500 else 16)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("wrapBody")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        heading(column, "wrap", "确认跨行文字")
        _label(column, f"已遮住 {applied} 处，另有 {count} 处跨行待确认", "wrapTitle")
        if remaining:
            _label(column, f"还有 {remaining} 处未在此显示，本次不会遮住，请另行复核。", "wrapRemaining")

        # Reserve a scrollbar's width when the available space is tight. Keep
        # both crops on the same row, with their original aspect ratio.
        cards = QHBoxLayout()
        cards.setSpacing(12)
        content_width = width - 2 * margin - 18 - cards.spacing() * (count - 1)
        preview_width = max(1, min(580 if count == 1 else 290, content_width // count - 22))
        for index, (page, pic) in enumerate(previews, 1):
            frame = QFrame()
            frame.setObjectName("wrapCard")
            card = QVBoxLayout(frame)
            card.setContentsMargins(10, 12, 10, 12)
            caption = (f"第 {page} 页 · 位置 {index}" if preview_width < 180
                       else f"第 {page} 页    ·    跨行位置 {index}")
            _label(card, caption, "wrapCaption")
            preview = QLabel()
            preview.setObjectName("wrapPreview")
            preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            preview.setAccessibleName(f"第 {page} 页跨行位置 {index} 的两段原文")
            if pic.deviceIndependentSize().width() > preview_width:
                pic = pic.scaledToWidth(round(preview_width * pic.devicePixelRatio()),
                                        Qt.TransformationMode.SmoothTransformation)
            preview.setPixmap(pic)
            card.addWidget(preview)
            cards.addWidget(frame)
        column.addLayout(cards)
        _label(column, "每组橙框标出同一个词的两段，请核对后再遮住。", "wrapHint")
        if notice:
            _label(column, notice, "wrapNotice")
        column.addStretch()
        scroll.setWidget(body)

        buttons = QHBoxLayout()
        individual = QPushButton("逐条复核")
        individual.setObjectName("wrapIndividual")
        individual.setDefault(True)
        individual.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(individual)
        confirm = QPushButton("遮住这 1 处" if count == 1 else "同时遮住这 2 处")
        confirm.setIcon(icon("check", "#FFFFFF"))
        confirm.setProperty("pgRole", "primary")
        confirm.setObjectName("wrapConfirm")
        confirm.setAutoDefault(False)
        confirm.clicked.connect(self.accept)
        buttons.addWidget(confirm)
        outer.addLayout(buttons)
        individual.setFocus()

        self.ensurePolished()
        height = (column.heightForWidth(width - 2 * margin) + buttons.sizeHint().height()
                  + 2 * vertical + outer.spacing() + 4)
        self.setFixedWidth(width)
        self.resize(width, min(area.height() - 80, height))
