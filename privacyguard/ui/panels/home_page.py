# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Start screen. The main window owns all file validation and dispatch."""
from PyQt6.QtCore import QEvent, QSize, Qt, pyqtSignal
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
    ("pdf", "PDF 脱敏", "自动识别或手动遮罩", Theme.LIGHT["danger_soft"], "PDF 文档 (*.pdf)"),
    ("word", "Word 替换", "替换文字并对比预览", Theme.LIGHT["hover"], "Word 文档 (*.docx *.doc)"),
    ("batch", "批量 Word", "多份文档统一替换", "#f1edff", ""),
    ("images", "图片合并 PDF", "调整图片顺序后合并", Theme.LIGHT["hover"], "图片 (*.jpg *.jpeg *.png *.bmp *.tif *.tiff)"),
)
_SUB = Theme.LIGHT["text_secondary"]
_DARK = Theme.LIGHT["text"]
_WARM = Theme.LIGHT["warning"]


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


def _button(name, title, icon=None):
    button = QPushButton(title if icon else "")
    button.setObjectName(name)
    button.setAccessibleName(title)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAutoDefault(False)
    button.setMinimumHeight(38)
    if icon:
        button.setIcon(_icon(icon))
        button.setIconSize(QSize(19, 19))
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
        self.setStyleSheet(button_rules("QFrame#mintHome > QPushButton", "quiet") +
                           button_rules("QPushButton#mintOpen", "primary") + """
            QFrame#mintHome { background:%(surface)s; border:none; }
            QFrame#mintHero { background:%(hover)s; border-radius:16px; }
            QFrame#mintGift { background:%(warning_soft)s; border-radius:15px; }
            QFrame#mintLine { background:%(border)s; border:none; }
            QFrame#mintHome > QPushButton { padding:3px 7px; font-size:14px; font-weight:400; }
            QPushButton#mintOpen { padding:3px 7px; font-size:16px; }
        """ % Theme.LIGHT)
        self.body = _stack(QVBoxLayout(self))
        self._header()
        self._hero()
        self._tools()
        self._support()
        self._footer(license_link, attribution)
        self._viewport = viewport
        self._layout_key = None
        viewport.installEventFilter(self)
        self._fit()

    def _header(self):
        self.header = _stack(QHBoxLayout(), 9)
        identity = _stack(QHBoxLayout(), 9)
        identity.addWidget(_Art("logo", 36))
        identity.addWidget(_label("脱敏卫士", 21, _DARK, 700))
        self.brand = _label("PrivacyGuard", 14, _SUB, 600)
        identity.addWidget(self.brand)
        self.lock = QWidget()
        row = _stack(QHBoxLayout(self.lock), 6)
        row.setContentsMargins(10, 0, 0, 0)
        row.addWidget(_Art("shield", 18))
        row.addWidget(_label("本地处理，文件不上传", 13, Theme.LIGHT["primary_pressed"]))
        identity.addWidget(self.lock)
        identity.addStretch()
        self.header.addLayout(identity)
        self.manual = _button("mintManual", "使用手册", "book")
        self.feedback = _button("mintFeedback", "反馈建议", "feedback")
        self.manual.clicked.connect(self.manualRequested)
        self.feedback.clicked.connect(self.feedbackRequested)
        actions = _stack(QHBoxLayout(), 9)
        actions.addWidget(self.manual)
        actions.addWidget(self.feedback)
        self.header.addLayout(actions)
        self.body.addLayout(self.header)

    def _hero(self):
        hero = QFrame()
        hero.setObjectName("mintHero")
        self.hero_row = _stack(QHBoxLayout(hero))
        column = _stack(QVBoxLayout(), 9)
        column.addStretch()
        self.headline = _label("从一份文件开始", 34, _DARK, 700)
        self.subtitle = _label("将 PDF、Word 或图片拖到这里")
        self.open_button = _button("mintOpen", "选择文件", "open")
        self.open_button.setIconSize(QSize(22, 22))
        self.open_button.setToolTip("打开 PDF、Word 或图片，可多选 Word 文档或图片")
        column.addWidget(self.headline)
        column.addWidget(self.subtitle)
        column.addSpacing(6)
        column.addWidget(self.open_button)
        column.addStretch()
        self.hero_row.addLayout(column)
        self.hero_row.addStretch()
        self.art = _Art("folder", 0)
        self.hero_row.addWidget(self.art)
        self.body.addWidget(hero, 1)

    def _tools(self):
        self.grid = _stack(QGridLayout())
        self._columns = 0
        self.tools, self.hints = [], []
        for key, title, hint, tint, file_filter in _ROUTES:
            button = _button("mint" + key.title(), title)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            button.setMinimumHeight(54)
            button.setToolTip(hint)
            row = _stack(QHBoxLayout(button), 11)
            row.setContentsMargins(3, 5, 3, 5)
            row.addStretch()
            tile = QFrame()
            tile.setStyleSheet(f"background:{tint};border:none;border-radius:11px;")
            tile.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            _stack(QHBoxLayout(tile)).addWidget(_Art(key, 42, 8))
            row.addWidget(tile)
            column = _stack(QVBoxLayout(), 4)
            detail = _label(hint, 12)
            self.hints.append(detail)
            for label in (_label(title, 15, _DARK, 600), detail):
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                column.addWidget(label)
            row.addLayout(column)
            row.addStretch()
            if key == "batch":
                button.clicked.connect(self.batchRequested)
            else:
                button.clicked.connect(
                    lambda _, t=title, f=file_filter, multi=key == "images": self._pick(t, f, multi)
                )
            self.tools.append(button)
        self.lines = [_line(self, vertical=True) for _ in range(3)]
        self.body.addLayout(self.grid)
        self.body.addWidget(_line(self, vertical=False))

    def _pick(self, title, file_filter, multiple):
        if multiple:
            paths, _ = QFileDialog.getOpenFileNames(self.window(), title, "", file_filter)
        else:
            path, _ = QFileDialog.getOpenFileName(self.window(), title, "", file_filter)
            paths = [path] if path else []
        if paths:
            self.filesChosen.emit(paths)

    def _support(self):
        self.support = _stack(QHBoxLayout(), 18)
        self.account = HomeQrButton("wx")
        self.account.setObjectName("mintAccount")
        self.donate = HomeQrButton("donate")
        self.donate.setObjectName("mintDonation")
        self.follow = _stack(QHBoxLayout(), 14)
        self.follow.addWidget(self.account, alignment=_CENTER)
        details = _stack(QVBoxLayout(), 5)
        details.addStretch()
        details.addWidget(_label("微信公众号", 13, Theme.LIGHT["primary"]))
        details.addWidget(_label("池州有个汪律师", 19, _DARK, 700))
        self.follow_tip = _label("扫码关注，了解新功能与办案技巧", 13)
        details.addWidget(self.follow_tip)
        details.addStretch()
        self.follow.addLayout(details, 1)
        self.support.addLayout(self.follow, 45)
        gift = QFrame()
        gift.setObjectName("mintGift")
        self.gift_row = _stack(QHBoxLayout(gift), 7)
        note = _stack(QVBoxLayout(), 7)
        heading = _stack(QHBoxLayout(), 7)
        heading.addWidget(_Art("heart", 22))
        heading.addWidget(_label("支持免费开发", 19, _WARM, 700))
        heading.addStretch()
        note.addStretch()
        note.addLayout(heading)
        self.tip = _label("", 13, _WARM)
        note.addWidget(self.tip)
        note.addStretch()
        self.gift_row.addLayout(note, 1)
        self.gift_row.addWidget(self.donate, alignment=_CENTER)
        self.support.addWidget(gift, 55)
        self.body.addLayout(self.support)

    def _footer(self, link, copyright_label):
        self.footer = _stack(QHBoxLayout(), 5)
        self.author = _label("汪立律师  ·  安徽始信律师事务所", 12)
        self.author.setToolTip("全栈律师｜前教师｜退伍军人")
        contact = _stack(QHBoxLayout(), 12)
        contact.addWidget(self.author)
        self.email = _link("mailto:491445490@qq.com", "491445490@qq.com")
        contact.addWidget(self.email)
        contact.addStretch()
        self.footer.addLayout(contact)
        self.rights = _stack(QHBoxLayout(), 8)
        link.setStyleSheet("font-size:12px;")
        copyright_label.setStyleSheet(f"font-size:12px;color:{_SUB};")
        self.rights.addStretch()
        self.rights.addWidget(link)
        self.rights.addWidget(copyright_label)
        self.footer.addLayout(self.rights)
        self.body.addLayout(self.footer)

    def _arrange_tools(self, cols):
        while self.grid.count():
            self.grid.takeAt(0)
        for index in range(7):
            self.grid.setColumnStretch(index, int(index % 2 == 0 and index < 2 * cols))
        for i, button in enumerate(self.tools):
            self.grid.addWidget(button, i // cols, 2 * (i % cols))
        for i, line in enumerate(self.lines):
            visible = i < len(self.tools) - len(self.tools) // cols
            if visible:
                row, col = divmod(i, cols - 1)
                self.grid.addWidget(line, row, 2 * col + 1, _CENTER)
            line.setVisible(visible)

    def _fit(self):
        width, height = self._viewport.width(), self._viewport.height()
        tight, narrow = height < 600, width < 730
        columns = 4 if width >= 806 else (2 if width >= 416 else 1)
        # Leave room for three physical pixels per QR module at 100% scaling.
        side = 100 if tight or narrow else (138 if height < 680 or width < 930 else 150)
        pad = max(12, width // 31, (width - 1480) // 2)
        trim = max(0, (height - 1040) // 2)
        full, small, tiny = width >= 940, width < 600, width < 470
        short_header, stacked = width < 780, width < 320
        v = 7 if tight else max(15, min(32, (height - 490) // 16))
        key = (pad, columns, side, tight, narrow, full, small, tiny, short_header, stacked, v, trim)
        if self._layout_key == key:
            return
        self._layout_key = key
        self.body.setContentsMargins(pad, v + trim, pad, v + trim)
        self.body.setSpacing(v)
        self.brand.setVisible(not small)
        self.lock.setVisible(not short_header)
        self.header.setSpacing(3 if tiny else 9)
        # At very high zoom the viewport can be narrower than a QR and its caption.
        for row in (self.header, self.follow, self.gift_row, self.rights):
            row.setDirection(_VERTICAL if stacked else _HORIZONTAL)
        self.subtitle.setWordWrap(stacked)
        self.author.setWordWrap(stacked)
        for button in (self.manual, self.feedback):
            button.setIconSize(QSize(0, 0) if tiny else QSize(19, 19))
        self.art.setVisible(not small)
        inset = max(10, min(102, pad * 2)) if not small else 14
        self.art.setFixedWidth(min(420, pad * 9))
        self.hero_row.setContentsMargins(inset, v, inset, v)
        font = 24 if narrow or tight else 38 if full else 30
        self.headline.setStyleSheet(f"font-size:{font}px;font-weight:700;color:{_DARK};")
        self.open_button.setFixedSize(156 if narrow else 164, 42 if tight else 46)
        if columns != self._columns:
            self._columns = columns
            self._arrange_tools(columns)
        for hint in self.hints:
            hint.setVisible(full)
        self.grid.setContentsMargins(0, 0 if tight else 9, 0, 0 if tight else 9)
        self.account.setFixedSize(side, side)
        self.donate.setFixedSize(side, side)
        self.support.setDirection(_VERTICAL if narrow else _HORIZONTAL)
        self.support.setSpacing(8 if narrow else 18)
        self.follow_tip.setText("点击二维码放大" if not full else "扫码关注，了解新功能与办案技巧")
        self.tip.setText("每次更新都离不开你的支持。\n如果用得顺手，欢迎微信扫码打赏。"
                         if full else "软件免费使用。\n欢迎微信扫码打赏。")
        margin = 9 if tight or narrow else 15
        edge = min(34, pad // 2)
        self.gift_row.setContentsMargins(edge, margin, edge, margin)
        self.footer.setDirection(_VERTICAL if short_header else _HORIZONTAL)
        self.email.setVisible(not tiny)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def eventFilter(self, obj, event):
        if obj is self._viewport and event.type() == QEvent.Type.Resize and self.isVisible():
            self._fit()
        return super().eventFilter(obj, event)


def _line(parent, vertical):
    line = QFrame(parent)
    line.setObjectName("mintLine")
    if vertical:
        line.setFixedSize(1, 45)
    else:
        line.setFixedHeight(1)
    return line


def _link(url, text):
    label = _label(f'<a href="{url}" style="color:{_SUB};text-decoration:none;">{text}</a>', 12)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    label.setOpenExternalLinks(True)
    return label
