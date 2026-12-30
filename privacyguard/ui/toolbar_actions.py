# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""按 Qt 实际按钮宽度分配工具栏空间，保持原按钮、信号和快捷键。"""

from PyQt6.QtCore import QSize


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


def size_actions(window, density_mode, scale):
    """cp86 先量文字和内边距。隐藏按钮也参与测量，避免从小窗恢复时读到旧宽度。"""
    floor, utility, compare, more = {
        "wide": (82, 98, 104, 76),
        "compact": (74, 90, 94, 70),
        "narrow": (68, 82, 84, 64),
    }[density_mode]
    extra, utility_extra = (8, 10) if scale >= 1.5 else ((4, 6) if scale >= 1.25 else (0, 0))
    for button, minimum, padding in (
        (window.btn_open, floor + extra, 30),
        (window.btn_feedback, utility + utility_extra, 40),
        (window.btn_compare_toggle, compare + utility_extra, 34),
        (window.btn_more, more + extra, 34),
        (window.btn_scan, 64, 36),
        (window.btn_save, 64, 36),
    ):
        window._set_toolbar_widget_width(button, min_width=minimum, extra=padding)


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
    else:
        yield window.btn_feedback, "使用/反馈"
    yield window.btn_search, "全文搜索"
    yield window.btn_review, "复核结果"
    yield window.btn_settings, "高级设置"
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
    active = pinned.union(b for b, _ in commands)
    if not menu.isEmpty():
        active.add(window.btn_more)
    measure = _measure(window, active | {window.btn_more})
    if pdf:
        # cp73 的窗口下限只需保留两个常驻操作和更多。其余宽度可在用户拖动时收回。
        window._region_toolbar_floor = measure(pinned | {window.btn_more})
    for button, title in commands:
        if width_budget is None or measure(active) <= width_budget:
            break
        active.add(window.btn_more)
        active.remove(button)
        action = menu.addAction(title, button.click)
        window._toolbar_overflow_proxies.append((action, button))
    for button, _ in commands:
        button.setVisible(button in active)
