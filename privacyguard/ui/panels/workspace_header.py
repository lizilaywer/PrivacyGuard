# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""全宽文档标题，不替换系统窗口、菜单、拖放或键盘处理。"""

import os
from html import escape
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QLabel, QSizePolicy, QWidget

from ..sky_icons import icon
from .. import toolbar_actions
from theme import Theme


def _label(text="", style=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setStyleSheet("background: transparent; color:#203754; font-size:13px; border:0;" + style)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


def _glyph(name, color="#203754"):
    label = _label()
    label.setPixmap(icon(name, color).pixmap(18, 18))
    return label


class WorkspaceHeader(QWidget):
    """三段等权布局。文件名按实际字宽从中间省略，保留后缀。"""

    def __init__(self, host):
        super().__init__()
        self.host = host
        self._name = ""
        self._state = None
        self.prompt = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        left = QHBoxLayout()
        left.setSpacing(10)
        logo = _label("PG", "background:#205BD8; color:white; font-weight:700; border-radius:7px;")
        logo.setFixedSize(29, 29)
        left.addWidget(logo)
        self.brand = _label("脱敏卫士", "font-size:19px; font-weight:700; color:#112746;")
        left.addWidget(self.brand)
        self.line = _label("", "background:#DBE4F1;")
        self.line.setFixedSize(1, 21)
        left.addWidget(self.line)
        self.kind = _glyph("file", "#E4404C")
        left.addWidget(self.kind)
        self.file = _label()
        self.file.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.file.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.file.installEventFilter(self)
        left.addWidget(self.file, 1)
        layout.addLayout(left, 1)
        self.steps = QWidget()
        self.row = QHBoxLayout(self.steps)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(7)
        layout.addWidget(self.steps)
        self.right = QHBoxLayout()
        self.right.setSpacing(6)
        self.right.addStretch(1)
        self.shield = _glyph("shield", "#126196")
        self.right.addWidget(self.shield)
        self.offline = _label("本地处理，文件不上传  ", "color:#155C93;")
        self.right.addWidget(self.offline)
        host.btn_workbench_feedback = host.create_btn("使用/反馈", host.show_feedback, style="secondary")
        layout.addLayout(self.right, 1)

    def add_settings(self, button):
        self.right.addWidget(button)
        self.right.addWidget(self.host.btn_workbench_feedback)

    def eventFilter(self, watched, event):
        if event.type() == event.Type.Resize:
            self._elide()
        return False

    def _elide(self):
        self.file.setText(self.file.fontMetrics().elidedText(
            self._name, Qt.TextElideMode.ElideMiddle, max(0, self.file.width() - 2)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adapt(self.width())

    def offer(self, banner):
        self.prompt = banner
        self.layout().insertWidget(1, banner)
        self.adapt(self.width())

    def withdraw(self, banner):
        if self.prompt is banner:
            self.layout().removeWidget(banner)
            self.prompt = None
            self.adapt(self.width())

    def adapt(self, width):
        offering = self.prompt is not None
        if offering:
            width = max(0, width - 520)
        self.shield.setVisible(width >= 1120)
        self.offline.setVisible(width >= 1120)
        self.brand.setVisible(width >= 705)
        self.line.setVisible(width >= 705)
        self.kind.setVisible(width >= 525)
        self.steps.setVisible(not offering and (width >= 845 or
                              (width >= 530 and bool(self._state) and bool(self._state[1]))))
        for button, text in ((self.host.btn_settings, "高级设置"),
                             (self.host.btn_workbench_feedback, "使用/反馈")):
            button.setText(text if width >= 905 else "")
            button.setFixedWidth(max(34, button.sizeHint().width()))

    def _process(self, mode, region, review, complete):
        while self.row.count():
            old = self.row.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        if region or mode not in ("pdf", "word"):
            danger = region == "截去"
            color, bg = ("#B82D29", "#FFF1EF") if danger else ("#205BD8", "#EAF1FF")
            name = region + "模式" if region else ("批量 Word" if mode == "batch" else "图片合并")
            chip = _label(name, f"color:{color};background:{bg};border-radius:8px;padding:6px 16px;font-weight:600;")
            self.row.addWidget(chip)
            return
        for index, text in enumerate(("识别" if mode == "pdf" else "替换", "复核", "导出")):
            if index:
                line = _label("", "background:#CBD9EE;")
                line.setFixedSize(21, 1)
                self.row.addWidget(line)
            selected = index == int(review)
            done = index < int(review) and complete
            shade = "#205BD8" if selected else ("#DCE9FF" if done else "#EFF3F8")
            ink = "white" if selected else ("#205BD8" if done else "#64738B")
            circle = _label(str(index + 1), f"border-radius:10px;color:{ink};background:{shade};font-size:12px;")
            circle.setFixedSize(20, 20)
            if done:
                circle.setPixmap(icon("check", "#205BD8").pixmap(14, 14))
            self.row.addWidget(circle)
            color = "#205BD8" if selected or done else "#5C718E"
            self.row.addWidget(_label(text, f"color:{color};font-weight:600;"))

    def refresh(self, mode):
        w = self.host
        region = toolbar_actions.region(w)
        review = bool((mode == "pdf" and w.doc and w._has_pdf_redactions()) or
                      (mode == "word" and w.word_doc and w._has_word_replacement_candidates()))
        complete = bool(mode == "pdf" and w.doc and
                        len(getattr(w, "_ocr_processed_pages", ())) == len(w.doc) and
                        not getattr(w, "_targeted_incomplete", False) and not w.active_task_type)
        state = (mode, region, review, complete)
        if state != self._state:
            self._state = state
            self._process(*state)
            self.kind.setPixmap(icon("file" if mode == "pdf" else "layers",
                                     "#E4404C" if mode == "pdf" else Theme.LIGHT["primary"]).pixmap(18, 18))
            self.adapt(self.width())
        if mode in ("pdf", "word"):
            suggestion = getattr(w, "_image_export_suggestion", "") if mode == "pdf" else ""
            self._name = os.path.basename(suggestion or w.file_path or "") or ("PDF 文档" if mode == "pdf" else "Word 文档")
        elif mode == "batch":
            self._name = f"已选 {len(w.batch_selected_files)} 个文档 · 启用 {w._count_enabled_word_rules()} 条规则"
        else:
            self._name = f"待合并图片 {w.image_merge_total_images} 张" if mode == "image_merge" else ""
        self.file.setToolTip("<qt>" + escape(self._name) + "</qt>")
        self._elide()

    def route_notice(self, message):
        """仅合并已由工作区常驻显示的操作说明。错误、检查和确认结果仍完整展示。"""
        mode = toolbar_actions.region(self.host)
        return bool((message.startswith("已定位第 ") and message.endswith(" 页，请核对选定位置。")
                     and getattr(self.host, "review_dock", None) and self.host.review_dock.isVisible()) or
                    (mode == "截去" and message.startswith("✂ 截去模式：")) or
                    (mode == "提取" and message.endswith("提取原文，不含本次遮罩和导出密码。")
                     and message.startswith(("在左侧上下拖选", "已提取第", "正在查看结果页"))))


def mount_header(window):
    # QMainWindow 的 menuWidget 占满左右停靠栏之上可用宽度，不接管 macOS 原生标题栏。
    top = window.workspace_top = QWidget()
    top.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    layout = QVBoxLayout(top)
    layout.setSpacing(0)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(window.workbench_panel)
    layout.addWidget(window.toolbar)
    window.setMenuWidget(top)
    toolbar_actions.install(window)
