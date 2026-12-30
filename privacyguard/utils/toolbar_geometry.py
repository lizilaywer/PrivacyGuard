# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Account for dock panels when fitting the existing toolbar to the screen."""
def reserved_dock_width(window):
    getter = getattr(window, "centralWidget", None)
    central = getter() if getter else None
    if central is None:
        return 0
    return max(0, window.width()-central.width())


def toolbar_width_budget(window, toolbar_width):
    screen = window.screen()
    if screen is None:
        return toolbar_width
    available = screen.availableGeometry().width() - reserved_dock_width(window) - 20
    return min(toolbar_width, max(0, available))


def make_room_for_growth(window, width, height=0, screen=None):
    """Keep a growing window on its original screen, including the native frame."""
    if not window.isVisible() or window.isMaximized() or window.isFullScreen() or window.isMinimized():
        return
    extra_w = max(0, width - window.width())
    extra_h = max(0, height - window.height())
    if not (extra_w or extra_h):
        return
    display = screen or window.screen()
    if display is None:
        return
    bounds = display.availableGeometry()
    frame = window.frameGeometry().adjusted(0, 0, extra_w, extra_h)
    if not bounds.isValid() or bounds.contains(frame):
        return
    left = max(bounds.left(), min(frame.left(), bounds.right() + 1 - frame.width()))
    top = max(bounds.top(), min(frame.top(), bounds.bottom() + 1 - frame.height()))
    window.move(left, top)


def workbench_width_floor(window):
    """旧配置的默认下限按工作台区分。保留用户自定值，屏幕放不下时另行收敛。"""
    width = getattr(window, "_base_min_window_width", 1100)
    if getattr(window, "current_ui_mode", None) == "pdf" and width == 1120:
        return 800
    return width


def fit_window_minimum(window, *, idle, screen=None):
    """Keep the native title bar reachable even on high-DPI laptop screens.

    Use logical pixels. Restore the configured workbench floor on entry, then
    let cp73 raise it for the visible toolbar. Never scale Qt geometry twice.
    """
    width, height = workbench_width_floor(window), window._base_min_window_height
    if idle:
        width, height = min(550, width), min(360, height)
    display = screen or window.screen()
    if display:
        area = display.availableGeometry()
        if area.width() > 0 and area.height() > 0:
            width = min(width, max(1, area.width() - 20))
            height = min(height, max(1, area.height() - 56))
    make_room_for_growth(window, width, height, display)
    window.setMinimumSize(width, height)
