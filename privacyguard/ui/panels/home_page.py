# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Start screen. The main window owns all file validation and dispatch."""
from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter
from PyQt6.QtWidgets import (
    QBoxLayout, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from privacyguard.ui.dialogs.home_qr import HomeQrButton
from privacyguard.ui.office_style import button_rules
from privacyguard.utils.app_paths import resource_root
from theme import Theme


_CENTER = Qt.AlignmentFlag.AlignCenter
_HORIZONTAL = QBoxLayout.Direction.LeftToRight
_VERTICAL = QBoxLayout.Direction.TopToBottom
_ROUTES = (
    ("pdf", "PDF 脱敏", "自动识别或手动遮罩", "PDF 文档 (*.pdf)"),
    ("word", "Word 替换", "替换文字并对比预览", "Word 文档 (*.docx *.doc)"),
    ("batch", "批量 Word", "多份文档统一替换", ""),
    ("images", "图片合并 PDF", "调整图片顺序后合并", "图片 (*.jpg *.jpeg *.png *.bmp *.tif *.tiff)"),
)
_SUB = Theme.LIGHT["text_secondary"]
_DARK = Theme.LIGHT["text"]


def _icon(name):
    base = resource_root() / "assets"
    path = base / ("logo/export/256/logo_default_256.png" if name == "logo" else f"icons/home_{name}.svg")
    return QIcon(str(path))


class _Art(QWidget):
    """Paint vectors at the current display scale without storing scaled copies."""

    def __init__(self, name, side, inset=0):
        super().__init__()
        self.icon = _icon(name)
        self.inset = inset
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if side:
            self.setFixedSize(side, side)
        else:
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            pad = self.inset
            self.icon.paint(painter, self.rect().adjusted(pad, pad, -pad, -pad))


def _label(text, size=14, color=_SUB, weight=400):
    label = QLabel(text)
    label.setStyleSheet(f"font-size:{size}px;color:{color};font-weight:{weight};background:transparent;")
    return label


def _stack(layout, spacing=0):
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    return layout


def _button(name, title):
    button = QPushButton(title)
    button.setObjectName(name)
    button.setAccessibleName(title)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAutoDefault(False)
    button.setMinimumHeight(38)
    return button


class HomePage(QFrame):
    """Idle content inside the existing scroll area. No document or worker state."""

    filesChosen = pyqtSignal(list)
    batchRequested = pyqtSignal()
    manualRequested = pyqtSignal()
    feedbackRequested = pyqtSignal()

    def __init__(self, viewport, license_link, attribution):
        super().__init__()
        # Keep the original Qt object names for existing automation.
        self.setObjectName("mintHome")
        self.setStyleSheet(button_rules("QPushButton#mintManual") +
                           button_rules("QPushButton#mintFeedback", "primary") +
                           button_rules("QPushButton#mintOpen", "primary") + """
            QFrame#mintHome { background:#FFF; border:1px solid #E2E8F0; border-radius:16px; }
            QFrame#mintHero { background:#EEF4FB; border:2px solid #0F6CBD; border-radius:15px; }
            QFrame#mintGift { background:#F9FBFD; border:1px solid #E2E8F0; border-radius:14px; }
            QFrame#mintLine { background:#E2E8F0; border:none; }
            QPushButton { font-size:13px; padding:0 10px; font-weight:600; }
            QPushButton#mintOpen { font-size:15px; }
        """)
        self.body = _stack(QVBoxLayout(self))
        self.body.addStretch(1)
        self._header()
        self.pair = _stack(QHBoxLayout(), 14)
        self.body.addLayout(self.pair)
        self._hero()
        self._support(license_link, attribution)
        self.body.addStretch(1)
        self._flow()
        self.body.addStretch(1)
        self.body.addWidget(_label("四大功能", 16, _DARK, 700))
        self._tools()
        self.body.addStretch(1)
        self._viewport = viewport
        self._layout_key = None
        viewport.installEventFilter(self)
        self._fit()

    def _header(self):
        self.body.addWidget(_label("选择开始方式", 22, _DARK, 700))
        self.subtitle = _label("打开或拖拽文件，系统会自动进入对应模式。所有处理本地完成，文档不出本机。", 13)
        self.subtitle.setWordWrap(True)
        self.body.addWidget(self.subtitle)
        self.tags = QWidget()
        tags = _stack(QHBoxLayout(self.tags), 8)
        for caption in ("本地离线", "智能 ＋ 手动"):
            tag = _label(caption)
            tag.setStyleSheet("background:#E9F2FB; color:#0F6CBD; border-radius:8px;"
                              "padding:4px 12px; font-size:11px; font-weight:600;")
            tags.addWidget(tag)
        tags.addStretch()
        self.body.addWidget(self.tags)

    def _hero(self):
        hero = QFrame()
        hero.setObjectName("mintHero")
        self.hero_row = _stack(QHBoxLayout(hero), 14)
        badge = QFrame()
        badge.setStyleSheet("background:#0F6CBD;border-radius:26px;")
        self.art = _Art("open", 52, 12)
        _stack(QHBoxLayout(badge)).addWidget(self.art)
        self.hero_row.addWidget(badge, alignment=_CENTER)
        copy = _stack(QVBoxLayout(), 6)
        self.action = _label("把文件拖到这里，或点击选择", 15, _DARK, 700)
        self.action.setWordWrap(True)
        self.prompt = _label("支持 PDF、Word 和图片", 12)
        copy.addStretch()
        copy.addWidget(self.action)
        copy.addWidget(self.prompt)
        copy.addStretch()
        self.hero_row.addLayout(copy, 1)
        self.open_button = _button("mintOpen", "选择文件")
        self.open_button.setToolTip("打开 PDF、Word 或图片，可多选 Word 文档或图片")
        self.hero_row.addWidget(self.open_button, alignment=_CENTER)
        self.pair.addWidget(hero, 46)

    def _support(self, link, copyright_label):
        frame = QFrame()
        frame.setObjectName("mintGift")
        self.support = _stack(QHBoxLayout(frame), 12)
        self.support.setContentsMargins(15, 12, 15, 12)
        bio = _stack(QVBoxLayout(), 5)
        bio.addWidget(_label("开发者与支持", 15, _DARK, 700))
        self.author = _label("汪立 · 安徽始信律师事务所执业律师", 12, _DARK, 600)
        self.author.setWordWrap(True)
        bio.addWidget(self.author)
        self.intro = _label("全栈律师｜前教师｜退伍军人", 12)
        bio.addWidget(self.intro)
        bio.addWidget(_link("mailto:491445490@qq.com", "491445490@qq.com"))
        self.rights = _stack(QHBoxLayout(), 6)
        link.setStyleSheet("font-size:12px;")
        copyright_label.setStyleSheet(f"font-size:12px;color:{_SUB};")
        self.rights.addWidget(link)
        self.rights.addWidget(copyright_label)
        self.rights.addStretch()
        bio.addLayout(self.rights)
        self.feedback = _button("mintFeedback", "反馈建议")
        self.manual = _button("mintManual", "使用手册")
        self.feedback.clicked.connect(self.feedbackRequested)
        self.manual.clicked.connect(self.manualRequested)
        self.actions = _stack(QHBoxLayout(), 7)
        for button in (self.feedback, self.manual):
            button.setMinimumHeight(32)
            self.actions.addWidget(button)
        bio.addLayout(self.actions)
        self.support.addLayout(bio, 1)
        self.codes = _stack(QHBoxLayout(), 10)
        self.account = HomeQrButton("wx")
        self.account.setObjectName("mintAccount")
        self.donate = HomeQrButton("donate")
        self.donate.setObjectName("mintDonation")
        self.reward = _button("classicGift", "打赏支持")
        self.reward.setMinimumHeight(32)
        self.reward.setStyleSheet("""
            QPushButton { color:white;background:#0B8555;border:1px solid #0B8555;border-radius:9px; }
            QPushButton:hover, QPushButton:focus { background:#087548; border-color:#104936; }
        """)
        self.reward.clicked.connect(self.donate.click)
        self.actions.addWidget(self.reward)
        for code, text, color in ((self.account, "池州有个汪律师", _SUB), (self.donate, "打赏支持", "#087748")):
            column = _stack(QVBoxLayout(), 3)
            column.addWidget(code, alignment=_CENTER)
            column.addWidget(_label(text, 12, color, 600), alignment=_CENTER)
            self.codes.addLayout(column)
        self.support.addLayout(self.codes)
        self.pair.addWidget(frame, 54)

    def _flow(self):
        self.flow = QWidget()
        row = _stack(QHBoxLayout(self.flow), 12)
        self.lines = []
        row.addWidget(_label("推荐流程", 13, _SUB, 600))
        for i, (title, hint) in enumerate((("导入文件", "打开或拖拽，自动分流"),
                                            ("脱敏处理", "智能识别、手动框选或规则替换"),
                                            ("导出结果", "复核、加密与脱敏报告"))):
            line = QFrame(self.flow)
            line.setObjectName("mintLine")
            line.setFixedSize(1, 32)
            self.lines.append(line)
            row.addWidget(line)
            step = _label(str(i+1), 13, "#FFFFFF" if i == 0 else _SUB, 600)
            step.setAlignment(_CENTER)
            step.setFixedSize(30, 30)
            step.setStyleSheet(step.styleSheet() + f"border-radius:15px;background:{'#0F6CBD' if not i else '#EFF2F6'};")
            row.addWidget(step)
            text = _stack(QVBoxLayout(), 2)
            text.addWidget(_label(title, 13, _DARK, 600))
            text.addWidget(_label(hint, 12))
            row.addLayout(text)
        row.addStretch()
        self.body.addWidget(self.flow)

    def _tools(self):
        self.grid = _stack(QGridLayout(), 12)
        self._columns = 0
        self.tools, self.hints, self.types = [], [], []
        tones = (("PDF", "#D64545", "#F6FAFF", "#D7E7F8"), ("W", "#2563EB", "#F5FBF8", "#D8EFE3"),
                 ("批", "#B54708", "#FFF9F2", "#FAE3C8"), ("图", "#15803D", "#F8FAFC", "#E2E8F0"))
        for (key, title, hint, file_filter), (mark, ink, bg, edge) in zip(_ROUTES, tones):
            button = _button("mint" + key.title(), title)
            button.setText("")
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            button.setMinimumHeight(60)
            button.setToolTip(hint)
            button.setStyleSheet(f"""
                QPushButton {{ background:{bg};border:1px solid {edge};border-radius:14px;padding:0; }}
                QPushButton:focus, QPushButton:hover {{ border: 2px solid {ink}; }}
                QPushButton:pressed {{ background:{edge}; }}
            """)
            row = _stack(QHBoxLayout(button), 10)
            row.setContentsMargins(13, 7, 13, 7)
            badge = _label(mark, 13, "#FFFFFF", 700)
            badge.setFixedSize(40, 40)
            badge.setStyleSheet(badge.styleSheet() + f"background:{ink};border-radius:10px;")
            badge.setAlignment(_CENTER)
            row.addWidget(badge)
            column = _stack(QVBoxLayout(), 4)
            column.addStretch()
            detail = _label(hint, 12)
            self.hints.append(detail)
            column.addWidget(_label(title, 15, _DARK, 600))
            column.addWidget(detail)
            column.addStretch()
            row.addLayout(column, 1)
            kind = _label({"images": "图片转 PDF", "batch": "批量处理"}.get(key, "单文档"), 11, _SUB, 600)
            kind.setStyleSheet(kind.styleSheet() + f"padding:4px 12px;background:{edge};border-radius:8px;")
            row.addWidget(kind, alignment=_CENTER)
            self.types.append(kind)
            for label in button.findChildren(QLabel):
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            if key == "batch":
                button.clicked.connect(self.batchRequested)
            else:
                button.clicked.connect(
                    lambda _, t=title, f=file_filter, multi=key == "images": self._pick(t, f, multi)
                )
            self.tools.append(button)
        self.body.addLayout(self.grid, 6)

    def _pick(self, title, file_filter, multiple):
        if multiple:
            paths, _ = QFileDialog.getOpenFileNames(self.window(), title, "", file_filter)
        else:
            path, _ = QFileDialog.getOpenFileName(self.window(), title, "", file_filter)
            paths = [path] if path else []
        if paths:
            self.filesChosen.emit(paths)

    def _fit(self):
        width, height = self._viewport.width(), self._viewport.height()
        pad = max(9, min(30, width // 42))
        tight = height < 660
        side = 100 if tight or width < 980 else (118 if width < 1320 else 140)
        wide = width >= 1100
        cols = 2 if width >= 775 else 1
        tiny, small = width < 400, width < 590
        key = (pad, tight, side, wide, cols, tiny, small, width >= 900, width < 350, width < 465, width < 650)
        if self._layout_key == key:
            return
        self._layout_key = key
        self.body.setContentsMargins(pad, 12 if tight else pad, pad, 12 if tight else pad)
        self.body.setSpacing(7 if tight else 13)
        self.pair.setSpacing(8 if tight else 14)
        self.pair.setDirection(_HORIZONTAL if wide else _VERTICAL)
        self.support.setContentsMargins(5 if tiny else 15, 12, 5 if tiny else 15, 12)
        self.support.setDirection(_VERTICAL if small else _HORIZONTAL)
        self.codes.setDirection(_VERTICAL if width < 350 else _HORIZONTAL)
        self.actions.setDirection(_VERTICAL if width < 400 else _HORIZONTAL)
        self.rights.setDirection(_VERTICAL if width < 350 else _HORIZONTAL)
        self.hero_row.setDirection(_VERTICAL if width < 465 else _HORIZONTAL)
        self.prompt.setVisible(not tiny)
        self.hero_row.setContentsMargins(18, 8 if tight else 16, 18, 8 if tight else 16)
        self.open_button.setFixedSize(126 if small else 164, 40)
        self.flow.setVisible(not tight and width >= 900)
        self.tags.setVisible(not tight)
        self.intro.setVisible(not tight)
        self.account.setFixedSize(side, side)
        self.donate.setFixedSize(side, side)
        for kind, hint in zip(self.types, self.hints):
            kind.setVisible(not tiny)
            hint.setVisible(not tiny)
        if cols != self._columns:
            self._columns = cols
            while self.grid.count():
                self.grid.takeAt(0)
            self.grid.setColumnStretch(0, 1)
            self.grid.setColumnStretch(1, int(cols == 2))
            for i, button in enumerate(self.tools):
                self.grid.addWidget(button, i // cols, i % cols)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def eventFilter(self, obj, event):
        if obj is self._viewport and event.type() == QEvent.Type.Resize and self.isVisible():
            self._fit()
        return super().eventFilter(obj, event)


def _link(url, text):
    label = _label(f'<a href="{url}" style="color:{_SUB};text-decoration:none;">{text}</a>', 12)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    label.setOpenExternalLinks(True)
    return label
