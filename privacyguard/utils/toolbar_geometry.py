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
