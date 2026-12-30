# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""按 Qt 实际按钮宽度分配工具栏空间，保持原按钮、信号和快捷键。"""

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QLabel, QPushButton

from .office_style import button_rules
from .sky_icons import icon


def sync_region_buttons(window):
    """提取、截去等高等宽。文字和图标都计入宽度，不再沿用撤销按钮的方形尺寸。"""
    buttons = (window.btn_extract, window.btn_crop)
    side = 18 if window.btn_extract.minimumHeight() < 39 else 20
    for button in buttons:
        button.setIconSize(QSize(side, side))
        button.ensurePolished()
    width = max(max(b.sizeHint().width(), b.fontMetrics().horizontalAdvance(b.text()) + side + 22)
                for b in buttons)
    for button in buttons:
        button.setFixedWidth(width)


def _measure(window, buttons):
    """只读控件的逻辑像素。切勿逐个显示/隐藏试算，避免焦点丢失和重复布局。"""
    layout = window.toolbar_layout
    edges = layout.contentsMargins()
    widths = {b: max(b.minimumWidth(), min(b.sizeHint().width(), b.maximumWidth())) for b in buttons}
    groups = []
    for i in range(layout.count()):
        frame = layout.itemAt(i).widget()
        if frame is None:  # cp86 两个 stretch 不占最小宽
            continue
        row = frame.layout()
        margins = row.contentsMargins()
        group = {row.itemAt(j).widget() for j in range(row.count())}
        groups.append((group, row.spacing(), margins.left() + margins.right()))

    def measure(active):
        total = edges.left() + edges.right()
        occupied = 0
        for group, gap, padding in groups:
            members = group & active
            if members:
                total += sum(widths[b] for b in members) + (len(members) - 1) * gap + padding
                occupied += 1
        return total + max(0, occupied - 1) * layout.spacing()

    return measure


def _commands(window, pdf):
    """依次收起次要操作。仅有侧栏挤占大部分宽度时，才会折叠主动作。"""
    if pdf:
        yield window.btn_reset, "重置文档"
        yield window.btn_bookmark, "书签"
        yield window.btn_encrypt, "导出加密"
        yield window.btn_fit_utility, "适应页面"
        yield window.btn_redo, "恢复"
        yield window.cb_page_view, "页面总览"
        yield window.btn_remove_watermark, "去水印"
    if not pdf:
        yield window.btn_word_rules, "替换规则"
    yield window.btn_search, "全文搜索"
    yield window.btn_review, "复核结果"
    if pdf:
        yield window.rb_color, "取色遮罩"
        yield window.btn_undo, "撤销"
        yield window.rb_white, "白色遮罩"
        yield window.rb_black, "黑色遮罩"
    yield window.btn_open, "打开文件"
    yield window.btn_scan, window.btn_scan.toolTip()
    yield window.btn_save, window.btn_save.toolTip()


def fit_actions(window, width_budget, *, pdf):
    """只收纳允许折叠的操作。提取、截去常驻 PDF 顶栏，原有启用条件和选中状态不变。"""
    menu = window.toolbar_more_menu
    commands = tuple(_commands(window, pdf))
    pinned = {window.btn_extract, window.btn_crop} if pdf else set()
    pinned.add(window.btn_settings)
    mode = region(window)
    extra = {window.btn_region_exit, window.region_tip} if mode else set()
    if mode == "提取":
        extra.add(window.btn_result_export)
    active = pinned.union((b for b, _ in commands), extra)
    if not menu.isEmpty():
        active.add(window.btn_more)
    measure = _measure(window, active | {window.btn_more})
    if pdf:
        window._region_toolbar_floor = measure(pinned | {window.btn_more})

    def collapse(button, title):
        active.add(window.btn_more)
        active.remove(button)
        action = menu.addAction(title, button.click)
        window._toolbar_overflow_proxies.append((action, button))

    if pdf and width_budget is not None and width_budget <= 830 and not mode:
        for button, title in commands:
            if button in (window.cb_page_view, window.btn_redo):
                collapse(button, title)
    if mode:
        keep = {window.btn_open}
        if mode == "截去":
            keep.update((window.btn_save, window.btn_undo, window.btn_redo))
        for button, title in commands:
            if button not in keep:
                collapse(button, "导出主文档" if button is window.btn_save else title)
        if width_budget is not None and measure(active) > width_budget:
            active.discard(window.region_tip)
    order = list(commands)
    if mode:
        order.append((window.btn_region_exit, "退出" + mode))
        if mode == "提取":
            order.append((window.btn_result_export, "导出提取结果"))
    for button, title in order:
        if width_budget is None or measure(active) <= width_budget:
            break
        if button in active:
            collapse(button, title)
    for button, _ in commands:
        button.setVisible(button in active)
    for button in extra:
        button.setVisible(button in active)


def region(w):
    if getattr(w, "current_ui_mode", None) == "pdf":
        if getattr(w, "_extract_active", False):
            return "提取"
        if getattr(w, "_crop_active", False):
            return "截去"
    return ""


def install(w):
    """cp123 复用原信号。顶栏导出提取结果与浮条严格走同一个确认流程。"""
    w.btn_region_exit = QPushButton("退出提取")
    w.btn_result_export = QPushButton("导出提取结果")
    w.btn_result_export.setToolTip("只导出提取的原文，不含本次遮罩和导出密码")
    w.btn_region_exit.clicked.connect(
        lambda: (w.btn_extract if region(w) == "提取" else w.btn_crop).click() if region(w) else None)
    w.btn_result_export.clicked.connect(
        lambda: w.extract_side_panel.btn_export.click() if region(w) == "提取" else None)
    w.toolbar_utility_layout.insertWidget(w.toolbar_utility_layout.indexOf(w.btn_save), w.btn_region_exit)
    w.toolbar_utility_layout.addWidget(w.btn_result_export)
    w.btn_word_rules = QPushButton("替换规则")
    w.btn_word_rules.clicked.connect(w.open_word_replace_rules)
    w.toolbar_word_layout.insertWidget(0, w.btn_word_rules)
    w.toolbar_word_layout.addWidget(w.btn_more)
    w.region_tip = QLabel()
    w.region_tip.setStyleSheet("color:#526887;font-size:13px;border:0;background:transparent;")
    w.toolbar_edit_layout.addWidget(w.region_tip)
    for b in (w.btn_region_exit, w.btn_result_export, w.region_tip):
        b.hide()
    for b, action in ((w.btn_undo, QKeySequence.StandardKey.Undo), (w.btn_redo, QKeySequence.StandardKey.Redo)):
        seq = QKeySequence(action).toString(QKeySequence.SequenceFormat.NativeText)
        b.setToolTip(b.toolTip().split(" (")[0] + f" ({seq})")


def _style(b, name="", role="quiet", active=False, height=36):
    ink = "#FFFFFF" if role == "primary" or active else "#18212F"
    if name:
        graphic = icon(name, ink)
        if b.icon().cacheKey() != graphic.cacheKey():
            b.setIcon(graphic)
    b.setIconSize(QSize(17, 17))
    b.setFixedHeight(height)
    padding = 11 if b.text() else 9
    style = button_rules(role="secondary" if role == "quiet" else role) + f"""
        QPushButton {{ font-size: 13px; padding:0 {padding}px; border-radius:9px;
                       font-weight:{600 if role in ("primary", "emphasis") else 400}; }}
        QPushButton:disabled {{ border-color: transparent; }}
        QPushButton::menu-indicator {{ subcontrol-position: right center; }}
        QPushButton:checked:enabled {{ background:#0F6CBD; color:white; border-color:#0F6CBD; }}
        QPushButton:checked:focus:enabled {{ border-color:#132D51; }}
        QPushButton:checked:hover:enabled {{ background:#0B5CA3; }}
    """
    if b.menu():
        style += "QPushButton {padding-right:18px;}"
    if role == "quiet":
        style += """QPushButton { background:#F9FBFD; }
                    QPushButton:disabled { background:#F5F7FA; }
                    QPushButton:checked:enabled {background:#D8E6FF;color:#1646AE;border-color:#BED2FF;}"""
    if b.styleSheet() != style:
        b.setStyleSheet(style)
    b.ensurePolished()
    b.setFixedWidth(max(33, b.sizeHint().width()))


def dress(w, width):
    """按逻辑像素适配。macOS 与 Windows 各自保留原生快捷键与字体度量。"""
    mode = region(w)
    wide = width >= 1260
    short = w.height() < 720
    h = 32 if short else 36
    w.toolbar.setFixedHeight(48 if short else 60)
    w.workbench_panel.setFixedHeight(49 if short else 62)
    w.toolbar_layout.setContentsMargins(12, 0, 15, 0)
    w.workbench_layout.setContentsMargins(16, 5 if short else 8, 16, 5 if short else 8)
    w.toolbar_layout.setSpacing(9)
    for row in (w.toolbar_primary_layout, w.toolbar_pdf_layout, w.toolbar_word_layout,
                w.toolbar_edit_layout, w.toolbar_utility_layout):
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8 if wide else 5)
    w.btn_word_rules.setVisible(w.current_ui_mode == "word")
    w.btn_word_rules.setEnabled(bool(w.word_doc))
    _style(w.btn_word_rules, "sliders", height=h)
    w.btn_region_exit.setText("退出" + mode)
    w.region_tip.setText("   在左页上下拖选，松手即追加到结果末页" if mode == "提取" else
                         "   在当前页上下拖选，松手后确认截去")
    for b in (w.btn_region_exit, w.region_tip, w.btn_result_export):
        b.setVisible(bool(mode) and (b != w.btn_result_export or mode == "提取"))
    w.cb_page_view.setText("")
    w.btn_search.setText("")
    w.btn_review.setText("复核" if wide else "")
    if w.current_ui_mode == "pdf" and width >= 850:
        w.btn_open.setText("打开")
        if mode != "提取":
            w.btn_save.setText("导出 PDF")
    w.btn_more.setText("更多工具" if wide and not mode else "更多")
    for b, glyph in ((w.btn_settings, "gear"), (w.btn_workbench_feedback, "help"),
                     (w.cb_page_view, "grid"), (w.btn_search, "search"), (w.btn_review, "review"),
                     (w.btn_remove_watermark, ""), (w.btn_more, "tools"), (w.btn_undo, "undo"),
                     (w.btn_redo, "redo"), (w.btn_fit_utility, "fit"), (w.btn_reset, "reset"),
                     (w.btn_compare_toggle, "panels"), (w.btn_highlight_filter, "filter"),
                     (w.btn_encrypt, ""), (w.btn_bookmark, ""), (w.rb_color, ""), (w.rb_black, ""),
                     (w.rb_white, "")):
        _style(b, glyph, height=h)
    w.sky_header.adapt(w.sky_header.width())
    for b, glyph in ((w.btn_extract, "take"), (w.btn_crop, "snip")):
        _style(b, glyph, "emphasis", b.isChecked(), h)
    _style(w.btn_region_exit, role="secondary", height=h)
    _style(w.btn_open, role="primary", height=h)
    if wide:
        w.btn_open.setFixedWidth(max(78, w.btn_open.sizeHint().width()))
    _style(w.btn_scan, role="primary", height=h)
    w.btn_scan.setStyleSheet(w.btn_scan.styleSheet() + """
        QPushButton:enabled { background:#0B8555;border-color:#0B8555; }
        QPushButton:hover:enabled { background:#087548; }
        QPushButton:focus:enabled { border-color:#104936; }
    """)
    _style(w.btn_save, role="primary", height=h)
    _style(w.btn_result_export, "out", "primary", height=h)
