# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""工作台密度。每轮按当前窗口重新计算，布局函数不持有窗口或文档。"""

from dataclasses import dataclass

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QSizePolicy

from theme import Theme


def layout_cards(layout, cards, density_mode, *, wide_columns):
    """阶段卡传入第一个控件，指标卡直接传入控件。重排前清掉上次的伸缩比例。"""
    if layout is None:
        return
    while layout.count():
        layout.takeAt(0)
    frames = list(cards)
    if not frames:
        return
    columns = {"narrow": 1, "compact": 2}.get(density_mode, wide_columns)
    for column in range(max(wide_columns, len(frames))):
        layout.setColumnStretch(column, int(column < columns))
    for row in range(len(frames)):
        layout.setRowStretch(row, 0)
    for index, frame in enumerate(frames):
        layout.addWidget(frame, *divmod(index, columns))


def rebuild_idle_action_layout(window, density_mode):
    """让首页主动作与支持入口在桌面端双列，窄窗口再收成单列。"""
    if not hasattr(window, "idle_action_buttons_layout"):
        return

    layout = window.idle_action_buttons_layout
    while layout.count():
        layout.takeAt(0)

    if density_mode == "narrow":
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 0)
        layout.addWidget(window.idle_start_card, 0, 0)
        layout.addWidget(window.idle_support_card, 1, 0)
    else:
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        layout.addWidget(window.idle_start_card, 0, 0)
        layout.addWidget(window.idle_support_card, 0, 1)


def rebuild_idle_support_actions_layout(window, density_mode):
    """重排首页支持区动作按钮，横排左对齐，窄窗口改为 2+1。"""
    if not hasattr(window, "idle_support_actions_layout"):
        return

    layout = window.idle_support_actions_layout
    while layout.count():
        layout.takeAt(0)

    buttons = [
        getattr(window, "btn_idle_feedback", None),
        getattr(window, "btn_idle_manual", None),
        getattr(window, "btn_idle_donate", None),
    ]
    buttons = [button for button in buttons if button]
    if not buttons:
        return

    for column in range(3):
        layout.setColumnStretch(column, 0)

    if density_mode == "narrow":
        # 窄窗口 2+1 换行，仍保持左对齐
        layout.addWidget(buttons[0], 0, 0)
        if len(buttons) > 1:
            layout.addWidget(buttons[1], 0, 1)
        if len(buttons) > 2:
            layout.addWidget(buttons[2], 1, 0)
    else:
        for index, button in enumerate(buttons):
            layout.addWidget(button, 0, index)


def rebuild_idle_route_layout(window, density_mode):
    """重排首页入口卡，保证桌面端严格 2x2 对齐。"""
    if not hasattr(window, "idle_routes_layout"):
        return

    layout = window.idle_routes_layout
    while layout.count():
        layout.takeAt(0)

    if density_mode == "narrow":
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 0)
        for row in range(max(1, len(getattr(window, "idle_route_cards", [])) + 1)):
            layout.setRowStretch(row, 0)
        for index, route_card in enumerate(getattr(window, "idle_route_cards", [])):
            layout.addWidget(route_card, index, 0)
    else:
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        layout.setRowStretch(0, 0)
        layout.setRowStretch(1, 0)
        for index, route_card in enumerate(getattr(window, "idle_route_cards", [])):
            layout.addWidget(route_card, index // 2, index % 2)


def rebuild_batch_action_layout(window, density_mode):
    """重排批量页动作区，宽窗口横排，中窗口两列，窄窗口单列。"""
    if not hasattr(window, "batch_actions_layout"):
        return

    layout = window.batch_actions_layout
    while layout.count():
        layout.takeAt(0)

    buttons = list(getattr(window, "batch_action_buttons", []))
    if not buttons:
        return

    for column in range(max(4, len(buttons))):
        layout.setColumnStretch(column, 0)
    for row in range(max(4, len(buttons))):
        layout.setRowStretch(row, 0)

    if density_mode == "narrow":
        layout.setColumnStretch(0, 1)
        for index, button in enumerate(buttons):
            layout.addWidget(button, index, 0)
    elif density_mode == "compact":
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        for index, button in enumerate(buttons):
            layout.addWidget(button, index // 2, index % 2)
    else:
        for column in range(len(buttons)):
            layout.setColumnStretch(column, 1)
        for index, button in enumerate(buttons):
            layout.addWidget(button, 0, index)


def rebuild_batch_detail_layout(window, density_mode):
    """重排批量页摘要/结果/日志区，宽窗口双区，窄窗口单列。"""
    if not hasattr(window, "batch_detail_layout"):
        return

    layout = window.batch_detail_layout
    while layout.count():
        layout.takeAt(0)

    summary_section = getattr(window, "batch_summary_section", None)
    result_section = getattr(window, "batch_result_section", None)
    log_section = getattr(window, "batch_log_section", None)
    if not summary_section or not result_section or not log_section:
        return

    for column in range(3):
        layout.setColumnStretch(column, 0)
    for row in range(3):
        layout.setRowStretch(row, 0)

    if density_mode == "narrow":
        layout.setHorizontalSpacing(0)
        layout.setVerticalSpacing(12)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 0)
        layout.addWidget(summary_section, 0, 0)
        layout.addWidget(result_section, 1, 0)
        layout.addWidget(log_section, 2, 0)
        layout.setRowStretch(0, 0)
        layout.setRowStretch(1, 1)
        layout.setRowStretch(2, 1)
    elif density_mode == "compact":
        layout.setHorizontalSpacing(12)
        layout.setVerticalSpacing(12)
        layout.setColumnStretch(0, 11)
        layout.setColumnStretch(1, 13)
        layout.addWidget(summary_section, 0, 0)
        layout.addWidget(result_section, 0, 1)
        layout.addWidget(log_section, 1, 0, 1, 2)
        layout.setRowStretch(0, 1)
        layout.setRowStretch(1, 1)
    else:
        layout.setHorizontalSpacing(14 if density_mode == "wide" else 12)
        layout.setVerticalSpacing(14 if density_mode == "wide" else 12)
        layout.setColumnStretch(0, 8)
        layout.setColumnStretch(1, 18)
        layout.addWidget(summary_section, 0, 0)
        layout.addWidget(log_section, 1, 0)
        layout.addWidget(result_section, 0, 1, 2, 1)
        layout.setRowStretch(0, 0)
        layout.setRowStretch(1, 1)


@dataclass(frozen=True)
class _Metrics:
    toolbar_height: int
    button_height: int
    side_margin: int
    vertical_margin: int
    spacing: int
    workbench_h_margin: int
    workbench_v_margin: int
    title_font_size: int
    subtitle_font_size: int
    chip_font_size: int
    meta_font_size: int
    workflow_font_size: int
    compare_header_height: int
    compare_header_font_size: int
    progress_height: int
    cancel_width: int
    batch_result_row_height: int
    current_mode: str
    density_mode: str
    logical_width: int
    is_tall_workspace_window: bool
    is_very_wide_workspace_window: bool
    is_ultra_wide_workspace_window: bool
    is_cinema_wide_workspace_window: bool
    is_workspace_mode: bool
    is_pdf_like_mode: bool


def _measure(scale, density_mode, width, height, current_mode):
    tier = 2 if scale >= 1.5 else 1 if scale >= 1.25 else 0
    toolbar_height = (58, 65, 70)[tier]
    button_height = (36, 39, 42)[tier]
    side_margin = (16, 14, 12)[tier]
    vertical_margin = (7, 8, 8)[tier]
    spacing = (10, 8, 7)[tier]
    workbench_h_margin = (18, 17, 16)[tier]
    workbench_v_margin = (12, 11, 11)[tier]
    title_font_size = (16, 16, 17)[tier]
    subtitle_font_size = (11, 12, 12)[tier]
    chip_font_size = (11, 12, 12)[tier]
    meta_font_size = 12
    workflow_font_size = (11, 11, 12)[tier]
    compare_header_height = (30, 32, 34)[tier]
    compare_header_font_size = 12
    progress_height = (24, 26, 30)[tier]
    cancel_width = (60, 68, 72)[tier]
    batch_result_row_height = (40, 44, 50)[tier]

    logical_height = max(760, height)
    logical_width = max(1200, width)
    is_tall_workspace_window = logical_height >= 980
    is_short_workspace_window = logical_height <= 760
    is_very_wide_workspace_window = logical_width >= 1760
    is_ultra_wide_workspace_window = logical_width >= 2140
    is_cinema_wide_workspace_window = logical_width >= 2460
    is_workspace_mode = current_mode in {"pdf", "word", "batch", "image_merge"}

    if density_mode == "narrow":
        side_margin = max(10, side_margin - 2)
        spacing = max(6, spacing - 1)
        title_font_size = max(15, title_font_size - 1)
    elif density_mode == "compact":
        side_margin = max(11, side_margin - 1)
        spacing = max(7, spacing - 1)

    if is_tall_workspace_window:
        toolbar_height += 2
        vertical_margin += 1
        spacing += 1
        title_font_size += 1
        subtitle_font_size += 1 if scale >= 1.25 else 0
    elif is_short_workspace_window:
        toolbar_height = max(56, toolbar_height - 2)
        button_height = max(34, button_height - 1)
        vertical_margin = max(6, vertical_margin - 1)
        spacing = max(6, spacing - 1)
        workbench_v_margin = max(10, workbench_v_margin - 1)

    is_pdf_like_mode = current_mode in {"pdf", "image_merge"}

    if current_mode == "idle":
        toolbar_height = max(42, toolbar_height - 10)
        vertical_margin = max(5, vertical_margin - 2)
        spacing = max(6, spacing - 1)
    elif is_pdf_like_mode:
        toolbar_height += 4
        vertical_margin += 1

    return _Metrics(
        toolbar_height=toolbar_height,
        button_height=button_height,
        side_margin=side_margin,
        vertical_margin=vertical_margin,
        spacing=spacing,
        workbench_h_margin=workbench_h_margin,
        workbench_v_margin=workbench_v_margin,
        title_font_size=title_font_size,
        subtitle_font_size=subtitle_font_size,
        chip_font_size=chip_font_size,
        meta_font_size=meta_font_size,
        workflow_font_size=workflow_font_size,
        compare_header_height=compare_header_height,
        compare_header_font_size=compare_header_font_size,
        progress_height=progress_height,
        cancel_width=cancel_width,
        batch_result_row_height=batch_result_row_height,
        current_mode=current_mode,
        density_mode=density_mode,
        logical_width=logical_width,
        is_tall_workspace_window=is_tall_workspace_window,
        is_very_wide_workspace_window=is_very_wide_workspace_window,
        is_ultra_wide_workspace_window=is_ultra_wide_workspace_window,
        is_cinema_wide_workspace_window=is_cinema_wide_workspace_window,
        is_workspace_mode=is_workspace_mode,
        is_pdf_like_mode=is_pdf_like_mode,
    )


def apply_density(window, density_mode):
    """按 Windows DPI 和当前工具栏密度收口高度、间距与命中区。"""
    if not hasattr(window, "toolbar") or not hasattr(window, "toolbar_layout"):
        return
    scale = window._get_display_scale_factor()
    m = _measure(scale, density_mode, window.width(), window.height(), getattr(window, "current_ui_mode", "idle"))
    window._workflow_step_font_size = m.workflow_font_size
    window._status_badge_font_size = m.chip_font_size
    window._toolbar_meta_font_size = m.meta_font_size
    window._button_density_metrics = {
        "button_font_size": 14 if scale >= 1.5 else 13,
        "button_padding_v": 8 if scale >= 1.5 else 7,
        "button_padding_h": 15 if scale >= 1.5 else 14,
        "icon_font_size": 16 if scale >= 1.25 else 14,
        "icon_padding_v": 5 if scale >= 1.25 else 4,
        "icon_padding_h": 10 if scale >= 1.25 else 8,
        "icon_min": 34 if scale >= 1.5 else (32 if scale >= 1.25 else 28),
    }
    if density_mode == "narrow":
        window._button_density_metrics["button_padding_h"] = max(12, window._button_density_metrics["button_padding_h"] - 2)
    elif density_mode == "compact":
        window._button_density_metrics["button_padding_h"] = max(13, window._button_density_metrics["button_padding_h"] - 1)

    _toolbar(window, m)
    _workspace(window, m)
    _controls(window, m)
    _typography(window, m)
    window._refresh_batch_result_filter_buttons()
    window._refresh_button_density_styles()
    rebuild_idle_support_actions_layout(window, density_mode)


def _toolbar(window, m):
    density_mode = m.density_mode
    toolbar_bottom_margin = m.vertical_margin + (4 if m.is_pdf_like_mode else (2 if m.current_mode != "idle" else 1))
    toolbar_extra_height = 5 if m.is_pdf_like_mode else (2 if m.current_mode != "idle" else 0)
    window.toolbar.setFixedHeight(m.toolbar_height + toolbar_extra_height)
    window.toolbar_layout.setContentsMargins(m.side_margin, m.vertical_margin, m.side_margin, toolbar_bottom_margin)
    window.toolbar_layout.setSpacing(max(10, m.spacing + 1))

    group_spacing = max(6, m.spacing - 2)  # cp84: 组内间距下限 4→6（避免按钮拥挤）
    group_margin_h = 0
    group_margin_v = 2 if m.is_pdf_like_mode else 1
    utility_spacing = group_spacing
    for group_layout in [
        getattr(window, "toolbar_primary_layout", None),
        getattr(window, "toolbar_word_layout", None),
        getattr(window, "toolbar_pdf_layout", None),
        getattr(window, "toolbar_edit_layout", None),
    ]:
        if group_layout is not None:
            group_layout.setContentsMargins(group_margin_h, group_margin_v, group_margin_h, group_margin_v)
            group_layout.setSpacing(group_spacing)
    if hasattr(window, "toolbar_utility_layout"):
        window.toolbar_utility_layout.setContentsMargins(0, group_margin_v, 0, group_margin_v)
        window.toolbar_utility_layout.setSpacing(utility_spacing)

    if hasattr(window, "workbench_layout"):
        window.workbench_layout.setContentsMargins(m.workbench_h_margin, m.workbench_v_margin, m.workbench_h_margin, m.workbench_v_margin)
        window.workbench_layout.setSpacing(6 if density_mode == "wide" else 5)
    if hasattr(window, "context_top_layout"):
        window.context_top_layout.setSpacing(14 if density_mode == "wide" else 10)
    if hasattr(window, "workbench_text_layout"):
        window.workbench_text_layout.setSpacing(4 if density_mode == "wide" else 3)


def _workspace(window, m):
    density_mode = m.density_mode
    workspace_stage_margin = 14 if density_mode == "wide" else (10 if density_mode == "compact" else 8)
    workspace_stage_top_margin = 10 if density_mode == "wide" else (8 if density_mode == "compact" else 6)
    # v40.1.5（用户反馈）：卡片下缘距压到最小——底条紧贴工作区卡片，
    # 中间显示区域最大化（原 16/14/10 的留白整段收回）
    workspace_stage_bottom_margin = 4 if density_mode == "wide" else (3 if density_mode == "compact" else 2)
    preview_shell_padding = 8 if density_mode == "wide" else (6 if density_mode == "compact" else 5)
    preview_content_padding = 10 if density_mode == "wide" else (8 if density_mode == "compact" else 6)
    preview_content_spacing = 12 if density_mode == "wide" else (10 if density_mode == "compact" else 8)
    compare_header_gap = 10 if density_mode == "wide" else 8
    batch_card_padding_h = 28 if density_mode == "wide" else (24 if density_mode == "compact" else 20)
    batch_card_padding_v = 24 if density_mode == "wide" else (20 if density_mode == "compact" else 18)
    batch_detail_padding_h = 18 if density_mode == "wide" else (16 if density_mode == "compact" else 14)
    batch_detail_padding_v = 16 if density_mode == "wide" else (14 if density_mode == "compact" else 12)
    batch_section_gap = 14 if density_mode == "wide" else (12 if density_mode == "compact" else 10)
    batch_minor_gap = 10 if density_mode == "wide" else (8 if density_mode == "compact" else 6)
    if m.is_workspace_mode:
        workspace_stage_margin = max(4, workspace_stage_margin - 6)
        workspace_stage_bottom_margin = max(2, workspace_stage_bottom_margin - 1)
    if m.is_very_wide_workspace_window:
        workspace_stage_margin = max(2, workspace_stage_margin - 2)
        batch_card_padding_h = max(20, batch_card_padding_h - 2)
        batch_detail_padding_h = max(14, batch_detail_padding_h - 1)
    if m.is_ultra_wide_workspace_window:
        workspace_stage_margin = max(2, workspace_stage_margin - 2)
        preview_shell_padding = max(3, preview_shell_padding - 1)
        preview_content_padding = max(4, preview_content_padding - 1)
        batch_card_padding_h = max(18, batch_card_padding_h - 2)
        batch_section_gap = max(10, batch_section_gap - 1)
    if m.is_cinema_wide_workspace_window:
        workspace_stage_margin = max(1, workspace_stage_margin - 1)
        preview_shell_padding = max(3, preview_shell_padding - 1)
        preview_content_padding = max(4, preview_content_padding - 1)
        batch_card_padding_h = max(16, batch_card_padding_h - 2)
        batch_detail_padding_h = max(12, batch_detail_padding_h - 1)
        batch_section_gap = max(9, batch_section_gap - 1)
    if m.is_workspace_mode and m.is_very_wide_workspace_window:
        m.workbench_h_margin = max(14, m.workbench_h_margin - 2)
    if m.is_workspace_mode and m.is_ultra_wide_workspace_window:
        m.workbench_h_margin = max(12, m.workbench_h_margin - 2)
    if m.is_workspace_mode and m.is_cinema_wide_workspace_window:
        m.workbench_h_margin = max(10, m.workbench_h_margin - 2)
    if getattr(window, "current_ui_mode", "idle") in {"pdf", "word"}:
        workspace_stage_top_margin = max(4, workspace_stage_top_margin - 2)
        preview_shell_padding = max(4, preview_shell_padding - 1)
        preview_content_padding = max(5, preview_content_padding - 2)
    if getattr(window, "current_ui_mode", "idle") == "pdf":
        workspace_stage_top_margin = max(3, workspace_stage_top_margin - 1)
        preview_shell_padding = max(3, preview_shell_padding - 1)
        preview_content_padding = max(4, preview_content_padding - 1)
    if m.is_tall_workspace_window and getattr(window, "current_ui_mode", "idle") in {"pdf", "word"}:
        workspace_stage_top_margin = max(2, workspace_stage_top_margin - 1)
        workspace_stage_bottom_margin = max(6, workspace_stage_bottom_margin - 2)
        preview_shell_padding = max(3, preview_shell_padding - 1)
        preview_content_padding = max(4, preview_content_padding - 1)
        preview_content_spacing = max(8, preview_content_spacing - 1)
    if m.is_tall_workspace_window and getattr(window, "current_ui_mode", "idle") == "batch":
        workspace_stage_top_margin = max(4, workspace_stage_top_margin - 1)
        workspace_stage_bottom_margin = max(8, workspace_stage_bottom_margin - 2)
        batch_card_padding_v = max(18, batch_card_padding_v - 2)
        batch_section_gap = max(10, batch_section_gap - 2)
    preview_top_padding = max(4, preview_content_padding - 1)
    if hasattr(window, "pdf_workspace_outer_layout"):
        window.pdf_workspace_outer_layout.setContentsMargins(
            workspace_stage_margin,
            workspace_stage_top_margin,
            workspace_stage_margin,
            workspace_stage_bottom_margin,
        )
    if hasattr(window, "word_compare_outer_layout"):
        window.word_compare_outer_layout.setContentsMargins(
            workspace_stage_margin,
            workspace_stage_top_margin,
            workspace_stage_margin,
            workspace_stage_bottom_margin,
        )
    if hasattr(window, "batch_outer_layout"):
        window.batch_outer_layout.setContentsMargins(
            workspace_stage_margin,
            workspace_stage_top_margin,
            workspace_stage_margin,
            workspace_stage_bottom_margin,
        )
    if hasattr(window, "merge_outer_layout"):
        window.merge_outer_layout.setContentsMargins(
            workspace_stage_margin,
            workspace_stage_top_margin,
            workspace_stage_margin,
            workspace_stage_bottom_margin,
        )
    preview_shell_cap = 2560 if density_mode == "wide" else (2240 if density_mode == "compact" else 1680)
    preview_shell_min = 1040
    if getattr(window, "current_ui_mode", "idle") == "word" and getattr(window, "word_compare_mode", False):
        preview_shell_cap = 2580 if density_mode == "wide" else (2260 if density_mode == "compact" else 1760)
        preview_shell_min = 1420 if density_mode == "wide" else (1220 if density_mode == "compact" else 980)
    elif getattr(window, "current_ui_mode", "idle") == "word" and not getattr(window, "word_compare_mode", False):
        preview_shell_cap = 2580 if density_mode == "wide" else (2220 if density_mode == "compact" else 1700)
        preview_shell_min = 1360 if density_mode == "wide" else (1160 if density_mode == "compact" else 940)
    elif getattr(window, "current_ui_mode", "idle") == "pdf":
        preview_shell_cap = 2600 if density_mode == "wide" else (2280 if density_mode == "compact" else 1760)
    if m.is_ultra_wide_workspace_window:
        preview_shell_cap += 140
    elif m.is_very_wide_workspace_window:
        preview_shell_cap += 80
    if m.is_cinema_wide_workspace_window:
        preview_shell_cap += 220
    preview_shell_width = min(
        preview_shell_cap,
        max(preview_shell_min, m.logical_width - (workspace_stage_margin * 2) - 8),
    )
    workspace_card_width = min(
        2280 if density_mode == "wide" else (1980 if density_mode == "compact" else 1500),
        max(1040, m.logical_width - (workspace_stage_margin * 2) - 16),
    )
    if m.is_ultra_wide_workspace_window:
        workspace_card_width = min(workspace_card_width + 140, m.logical_width - (workspace_stage_margin * 2) - 8)
    elif m.is_very_wide_workspace_window:
        workspace_card_width = min(workspace_card_width + 80, m.logical_width - (workspace_stage_margin * 2) - 8)
    if m.is_cinema_wide_workspace_window:
        workspace_card_width = min(workspace_card_width + 220, m.logical_width - (workspace_stage_margin * 2) - 8)
    if hasattr(window, "pdf_workspace_row_layout"):
        center_stretch = 28 if density_mode == "wide" else (22 if density_mode == "compact" else 16)
        if m.is_very_wide_workspace_window:
            center_stretch += 4
        if m.is_ultra_wide_workspace_window:
            center_stretch += 2
        if m.is_cinema_wide_workspace_window:
            center_stretch += 4
        side_stretch = 0 if m.is_ultra_wide_workspace_window else 1
        window.pdf_workspace_row_layout.setStretch(0, side_stretch)
        window.pdf_workspace_row_layout.setStretch(1, center_stretch)
        window.pdf_workspace_row_layout.setStretch(2, side_stretch)
    if hasattr(window, "pdf_workspace_shell_layout"):
        window.pdf_workspace_shell_layout.setContentsMargins(
            preview_shell_padding,
            preview_shell_padding,
            preview_shell_padding,
            preview_shell_padding,
        )
    if hasattr(window, "word_workspace_shell"):
        window.word_workspace_shell.setMaximumWidth(preview_shell_width)
    if hasattr(window, "word_workspace_row_layout"):
        center_stretch = 28 if density_mode == "wide" else (22 if density_mode == "compact" else 16)
        if m.is_very_wide_workspace_window:
            center_stretch += 4
        if m.is_ultra_wide_workspace_window:
            center_stretch += 2
        if m.is_cinema_wide_workspace_window:
            center_stretch += 4
        side_stretch = 0 if m.is_ultra_wide_workspace_window else 1
        window.word_workspace_row_layout.setStretch(0, side_stretch)
        window.word_workspace_row_layout.setStretch(1, center_stretch)
        window.word_workspace_row_layout.setStretch(2, side_stretch)
    if hasattr(window, "word_workspace_shell_layout"):
        window.word_workspace_shell_layout.setContentsMargins(
            preview_shell_padding,
            preview_shell_padding,
            preview_shell_padding,
            preview_shell_padding,
        )
        window.word_workspace_shell_layout.setSpacing(max(4, batch_minor_gap - 3))
    if hasattr(window, "batch_card"):
        window.batch_card.setMaximumWidth(workspace_card_width)
        window.batch_card.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding if m.is_tall_workspace_window else QSizePolicy.Policy.Maximum,
        )
    if hasattr(window, "batch_card_row_layout"):
        center_stretch = 18 if density_mode == "wide" else (14 if density_mode == "compact" else 10)
        if m.is_very_wide_workspace_window:
            center_stretch += 3
        if m.is_ultra_wide_workspace_window:
            center_stretch += 1
        if m.is_cinema_wide_workspace_window:
            center_stretch += 3
        side_stretch = 0 if m.is_ultra_wide_workspace_window else 1
        window.batch_card_row_layout.setStretch(0, side_stretch)
        window.batch_card_row_layout.setStretch(1, center_stretch)
        window.batch_card_row_layout.setStretch(2, side_stretch)
    if hasattr(window, "batch_card_layout"):
        window.batch_card_layout.setContentsMargins(
            batch_card_padding_h,
            batch_card_padding_v,
            batch_card_padding_h,
            batch_card_padding_v,
        )
        window.batch_card_layout.setSpacing(batch_section_gap)
    batch_left_rail_width = 380 if density_mode == "wide" else (350 if density_mode == "compact" else 16777215)
    if m.is_cinema_wide_workspace_window and batch_left_rail_width < 16777215:
        batch_left_rail_width = max(340, batch_left_rail_width - 20)
    if hasattr(window, "batch_summary_section"):
        window.batch_summary_section.setMaximumWidth(batch_left_rail_width)
        window.batch_summary_section.setMinimumWidth(0 if density_mode == "narrow" else max(280, batch_left_rail_width - 70))
    if hasattr(window, "batch_log_section"):
        window.batch_log_section.setMaximumWidth(batch_left_rail_width)
        window.batch_log_section.setMinimumWidth(0 if density_mode == "narrow" else max(280, batch_left_rail_width - 70))
    if hasattr(window, "batch_result_section"):
        window.batch_result_section.setMaximumWidth(16777215)
        batch_result_min_width = 0 if density_mode == "narrow" else (840 if density_mode == "wide" else 700)
        if m.is_cinema_wide_workspace_window and batch_result_min_width:
            batch_result_min_width += 140
        window.batch_result_section.setMinimumWidth(batch_result_min_width)
    if hasattr(window, "merge_card"):
        window.merge_card.setMaximumWidth(workspace_card_width)
        window.merge_card.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding if m.is_tall_workspace_window else QSizePolicy.Policy.Maximum,
        )
    if hasattr(window, "merge_card_layout"):
        window.merge_card_layout.setContentsMargins(
            batch_card_padding_h,
            batch_card_padding_v,
            batch_card_padding_h,
            batch_card_padding_v,
        )
        window.merge_card_layout.setSpacing(batch_section_gap)
    if hasattr(window, "merge_card_row_layout"):
        center_stretch = 14 if density_mode == "wide" else (12 if density_mode == "compact" else 8)
        if m.is_very_wide_workspace_window:
            center_stretch += 2
        if m.is_ultra_wide_workspace_window:
            center_stretch += 1
        if m.is_cinema_wide_workspace_window:
            center_stretch += 3
        side_stretch = 0 if m.is_ultra_wide_workspace_window else 1
        window.merge_card_row_layout.setStretch(0, side_stretch)
        window.merge_card_row_layout.setStretch(1, center_stretch)
        window.merge_card_row_layout.setStretch(2, side_stretch)
    if hasattr(window, "idle_outer_layout"):
        idle_side_margin = max(14, m.side_margin + (6 if m.is_very_wide_workspace_window else 8))
        if m.is_ultra_wide_workspace_window:
            idle_side_margin = max(12, idle_side_margin - 2)
        window.idle_outer_layout.setContentsMargins(idle_side_margin, 14, idle_side_margin, 26)
    if hasattr(window, "idle_card_layout"):
        idle_card_margin = 28 if density_mode == "wide" else (24 if density_mode == "compact" else 20)
        window.idle_card_layout.setContentsMargins(idle_card_margin, idle_card_margin - 4, idle_card_margin, idle_card_margin - 6)
        window.idle_card_layout.setSpacing(14 if density_mode == "wide" else 11)
    if hasattr(window, "idle_card"):
        window.idle_card.setMaximumWidth(16777215)  # 跟随窗口填满，均衡边距由 idle_outer_layout 控制
    if hasattr(window, "idle_hero_panel"):
        window.idle_hero_panel.setMaximumWidth(16777215)
    if hasattr(window, "idle_hero_layout"):
        window.idle_hero_layout.setSpacing(12 if density_mode == "wide" else 10)
    if hasattr(window, "idle_flow_panel"):
        window.idle_flow_panel.setMaximumWidth(16777215)
    if hasattr(window, "idle_section_panel"):
        window.idle_section_panel.setMaximumWidth(16777215)
    if hasattr(window, "idle_section_layout"):
        window.idle_section_layout.setSpacing(10 if density_mode == "wide" else 8)
    if hasattr(window, "idle_action_panel_layout"):
        window.idle_action_panel_layout.setContentsMargins(0, 2, 0, 2)
        window.idle_action_panel_layout.setSpacing(10 if density_mode == "wide" else 8)
    if hasattr(window, "idle_title_row_layout"):
        window.idle_title_row_layout.setSpacing(18 if density_mode == "wide" else 12)
    if hasattr(window, "idle_title_tools_layout"):
        window.idle_title_tools_layout.setSpacing(8 if density_mode == "wide" else 6)
    if hasattr(window, "idle_badge_row_layout"):
        window.idle_badge_row_layout.setSpacing(8 if density_mode == "wide" else 6)
    if hasattr(window, "idle_utility_row_layout"):
        window.idle_utility_row_layout.setSpacing(8 if density_mode == "wide" else 6)
    if hasattr(window, "idle_action_buttons_layout"):
        window.idle_action_buttons_layout.setHorizontalSpacing(16 if density_mode == "wide" else 12)
        window.idle_action_buttons_layout.setVerticalSpacing(10 if density_mode == "narrow" else 0)
    if hasattr(window, "idle_flow_layout"):
        window.idle_flow_layout.setContentsMargins(0, 2, 0, 0)
        window.idle_flow_layout.setSpacing(12 if density_mode == "wide" else 9)
    if hasattr(window, "idle_routes_layout"):
        window.idle_routes_layout.setHorizontalSpacing(16 if density_mode == "wide" else 12)
        window.idle_routes_layout.setVerticalSpacing(12 if density_mode == "wide" else 10)
    rebuild_idle_action_layout(window, density_mode)
    rebuild_idle_route_layout(window, density_mode)
    layout_cards(getattr(window, "batch_stage_layout", None), (card[0] for card in getattr(window, "batch_stage_cards", ())), density_mode, wide_columns=3)
    layout_cards(getattr(window, "batch_metrics_layout", None), getattr(window, "batch_metric_cards", ()), density_mode, wide_columns=4)
    rebuild_batch_action_layout(window, density_mode)
    rebuild_batch_detail_layout(window, density_mode)
    layout_cards(getattr(window, "merge_stage_layout", None), (card[0] for card in getattr(window, "merge_stage_cards", ())), density_mode, wide_columns=3)
    layout_cards(getattr(window, "merge_metrics_layout", None), getattr(window, "merge_metric_cards", ()), density_mode, wide_columns=3)
    for route_card in getattr(window, "idle_route_cards", []):
        route_card_height = 126 if density_mode == "wide" else (114 if density_mode == "compact" else 102)
        route_card.setMinimumHeight(route_card_height)
        route_card.setMaximumHeight(route_card_height + 18)
    if hasattr(window, "canvas_layout"):
        window.canvas_layout.setContentsMargins(
            preview_content_padding,
            preview_top_padding,
            preview_content_padding,
            preview_content_padding,
        )
        window.canvas_layout.setSpacing(preview_content_spacing)
    if hasattr(window, "word_compare_layout"):
        window.word_compare_layout.setContentsMargins(0, 0, 0, 0)
        window.word_compare_layout.setSpacing(max(4, preview_content_spacing - 5))
    if hasattr(window, "word_compare_header"):
        window.word_compare_header.setFixedHeight(m.compare_header_height)
    if hasattr(window, "word_header_layout"):
        window.word_header_layout.setSpacing(compare_header_gap)
        window.word_header_layout.setContentsMargins(0, 0, 0, 1)
    if hasattr(window, "original_panel_layout"):
        window.original_panel_layout.setContentsMargins(0, 0, 0, 0)
    if hasattr(window, "replaced_panel_layout"):
        window.replaced_panel_layout.setContentsMargins(0, 0, 0, 0)
    if hasattr(window, "batch_header_layout"):
        window.batch_header_layout.setContentsMargins(0, 0, 0, 2)
        window.batch_header_layout.setSpacing(batch_section_gap - 2)
    if hasattr(window, "batch_header_text_layout"):
        window.batch_header_text_layout.setSpacing(max(3, batch_minor_gap - 4))
    if hasattr(window, "batch_stage_layout"):
        window.batch_stage_layout.setContentsMargins(0, 0, 0, 0)
        window.batch_stage_layout.setHorizontalSpacing(batch_minor_gap + 2)
        window.batch_stage_layout.setVerticalSpacing(batch_minor_gap + 2)
    if hasattr(window, "batch_metrics_layout"):
        window.batch_metrics_layout.setContentsMargins(0, 0, 0, 0)
        window.batch_metrics_layout.setHorizontalSpacing(batch_minor_gap)
        window.batch_metrics_layout.setVerticalSpacing(batch_minor_gap)
    if hasattr(window, "merge_header_layout"):
        window.merge_header_layout.setContentsMargins(0, 0, 0, 2)
        window.merge_header_layout.setSpacing(batch_section_gap - 2)
    if hasattr(window, "merge_header_text_layout"):
        window.merge_header_text_layout.setSpacing(max(3, batch_minor_gap - 4))
    if hasattr(window, "merge_stage_layout"):
        window.merge_stage_layout.setContentsMargins(0, 0, 0, 0)
        window.merge_stage_layout.setHorizontalSpacing(batch_minor_gap + 2)
        window.merge_stage_layout.setVerticalSpacing(batch_minor_gap + 2)
    if hasattr(window, "merge_metrics_layout"):
        window.merge_metrics_layout.setContentsMargins(0, 0, 0, 0)
        window.merge_metrics_layout.setHorizontalSpacing(batch_minor_gap)
        window.merge_metrics_layout.setVerticalSpacing(batch_minor_gap)
    if hasattr(window, "batch_actions_layout"):
        window.batch_actions_layout.setContentsMargins(0, 2, 0, 0)
        window.batch_actions_layout.setHorizontalSpacing(batch_minor_gap)
        window.batch_actions_layout.setVerticalSpacing(batch_minor_gap)
    if hasattr(window, "batch_summary_section_layout"):
        window.batch_summary_section_layout.setContentsMargins(
            batch_detail_padding_h,
            batch_detail_padding_v,
            batch_detail_padding_h,
            batch_detail_padding_v,
        )
        window.batch_summary_section_layout.setSpacing(batch_minor_gap)
    if hasattr(window, "batch_result_section_layout"):
        window.batch_result_section_layout.setContentsMargins(
            batch_detail_padding_h,
            batch_detail_padding_v,
            batch_detail_padding_h,
            batch_detail_padding_v,
        )
        window.batch_result_section_layout.setSpacing(batch_minor_gap)
    if hasattr(window, "batch_log_section_layout"):
        window.batch_log_section_layout.setContentsMargins(
            batch_detail_padding_h,
            batch_detail_padding_v,
            batch_detail_padding_h,
            batch_detail_padding_v,
        )
        window.batch_log_section_layout.setSpacing(batch_minor_gap)
    if hasattr(window, "batch_result_toolbar"):
        window.batch_result_toolbar.setSpacing(max(6, batch_minor_gap - 1))
        window.batch_result_toolbar.setContentsMargins(0, 1, 0, 2)
        window.batch_result_toolbar.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    if hasattr(window, "batch_result_header_layout"):
        window.batch_result_header_layout.setContentsMargins(0, 0, 0, 0)
        window.batch_result_header_layout.setSpacing(batch_minor_gap + 4)
    if hasattr(window, "batch_summary_browser"):
        window.batch_summary_browser.setMinimumHeight(118 if density_mode == "wide" else (110 if density_mode == "compact" else 104))
        summary_max_height = 172 if density_mode == "wide" else (164 if density_mode == "compact" else 154)
        if m.is_tall_workspace_window:
            summary_max_height += 16
        window.batch_summary_browser.setMaximumHeight(summary_max_height)
    if hasattr(window, "batch_result_table"):
        result_min_height = 300 if density_mode == "wide" else (250 if density_mode == "compact" else 196)
        if m.is_tall_workspace_window:
            result_min_height += 40 if density_mode == "wide" else 28
        window.batch_result_table.setMinimumHeight(result_min_height)
        window.batch_result_table.setMaximumHeight(16777215)
        window.batch_result_table.setColumnWidth(0, 88 if density_mode == "wide" else (82 if density_mode == "compact" else 76))
        window.batch_result_table.setColumnWidth(3, 104 if density_mode == "wide" else (96 if density_mode == "compact" else 88))
    if hasattr(window, "batch_log_list"):
        log_min_height = 184 if density_mode == "wide" else (172 if density_mode == "compact" else 156)
        if m.is_tall_workspace_window:
            log_min_height += 24 if density_mode == "wide" else 18
        window.batch_log_list.setMinimumHeight(log_min_height)
        window.batch_log_list.setMaximumHeight(16777215)
    merge_metric_min_height = 108 if density_mode == "wide" else (100 if density_mode == "compact" else 94)
    for merge_card in getattr(window, "merge_metric_cards", []):
        if merge_card:
            merge_card.setMinimumHeight(merge_metric_min_height)
            merge_card.setMaximumHeight(16777215)


def _controls(window, m):
    density_mode = m.density_mode
    theme = Theme.LIGHT
    icon_button_size = m.button_height
    for icon_btn in [
        getattr(window, "btn_encrypt", None),  # cp72: 加密锁图标按钮与导航图标同尺寸
        getattr(window, "btn_search", None),   # cp81: 搜索放大镜图标按钮同尺寸
        getattr(window, "btn_undo", None),     # cp83: 撤销/恢复图标按钮同尺寸
        getattr(window, "btn_redo", None),
        getattr(window, "btn_bookmark", None),  # v40.1.4（#7）：书签图标纳入统一尺寸
        getattr(window, "btn_review", None),
        getattr(window, "btn_reset", None),     # v40.1.4（用户反馈）：全图标按钮统一方形
        getattr(window, "btn_fit", None),
        getattr(window, "btn_fit_utility", None),
        getattr(window, "btn_extract", None),  # v40.1.5（用户反馈）：提取/截去与其他图标统一
        getattr(window, "btn_crop", None),
    ]:
        if icon_btn:
            icon_btn.setFixedSize(icon_button_size, icon_button_size)
            icon_btn.setIconSize(QSize(max(14, icon_button_size - 14), max(14, icon_button_size - 14)))

    # v40.1.4（用户反馈 #5/#7）：遮罩/页面视图图标开关统一方形尺寸（防挤压重叠）
    for toggle_btn in (
        getattr(window, "rb_black", None), getattr(window, "rb_white", None),
        getattr(window, "rb_color", None), getattr(window, "cb_page_view", None),
    ):
        if toggle_btn:
            toggle_btn.setFixedSize(icon_button_size, icon_button_size)
            # v40.1.4（用户反馈）：与标准图标按钮同比例（-14），全工具栏字形统一
            toggle_btn.setIconSize(QSize(max(14, icon_button_size - 14), max(14, icon_button_size - 14)))

    # v40.1.4（用户反馈）：设置齿轮按钮与相邻文字按钮上下严格平齐（同
    # m.button_height），左右向内收窄（宽=高-6），齿轮图标缩一档不显大
    _btn_st = getattr(window, "btn_settings", None)
    if _btn_st is not None:
        _st_h = m.button_height
        # v40.1.4（用户反馈）：齿轮做小——宽度收窄（-10）+ 图标缩档，高与其他平齐
        _btn_st.setFixedSize(max(22, _st_h - 10), _st_h)
        _btn_st.setIconSize(QSize(max(12, _st_h - 18), max(12, _st_h - 18)))


    control_height = m.button_height
    group_height = control_height + (7 if m.is_pdf_like_mode else 4)


    for button in [
        getattr(window, "btn_open", None),
        getattr(window, "btn_remove_watermark", None),  # v40.1.4（用户反馈）：去水印与其他同高
        getattr(window, "btn_scan", None),
        getattr(window, "btn_idle_open", None),
        getattr(window, "btn_idle_feedback", None),
        getattr(window, "btn_idle_manual", None),
        getattr(window, "btn_idle_donate", None),
        getattr(window, "btn_compare_toggle", None),
        getattr(window, "rb_black", None),
        getattr(window, "rb_white", None),
        getattr(window, "cb_page_view", None),
        getattr(window, "btn_fit", None),
        getattr(window, "btn_fit_utility", None),
        getattr(window, "btn_settings", None),
        getattr(window, "btn_feedback", None),
        getattr(window, "btn_workbench_feedback", None),
        getattr(window, "btn_more", None),
        getattr(window, "btn_save", None),
        getattr(window, "btn_cancel_scan", None),  # v40.1.4（用户反馈）：取消按钮与其他同高
        getattr(window, "btn_extract", None),   # v40.1.5：提取/截去同高
        getattr(window, "btn_crop", None),
    ]:
        if button:
            button.setMinimumHeight(control_height)
            button.setMaximumHeight(control_height)


    for group in [
        getattr(window, "toolbar_primary_group", None),
        getattr(window, "toolbar_word_group", None),
        getattr(window, "toolbar_pdf_group", None),
        getattr(window, "toolbar_utility_group", None),
    ]:
        if group:
            group.setMinimumHeight(group_height)
            group.setMaximumHeight(group_height)

    idle_action_width = 220 if density_mode == "wide" else (190 if density_mode == "compact" else 160)
    if hasattr(window, "btn_idle_open"):
        idle_primary_height = control_height + 4
        window.btn_idle_open.setMinimumWidth(idle_action_width)
        window.btn_idle_open.setMaximumWidth(16777215 if density_mode != "narrow" else idle_action_width)
        window.btn_idle_open.setMinimumHeight(idle_primary_height)
        window.btn_idle_open.setMaximumHeight(idle_primary_height)
    if hasattr(window, "idle_start_card"):
        start_min_height = idle_primary_height + (78 if density_mode == "wide" else (72 if density_mode == "compact" else 84))
        window.idle_start_card.setMinimumHeight(start_min_height)
        window.idle_start_card.setMaximumHeight(16777215)
    if hasattr(window, "idle_start_footer_layout"):
        window.idle_start_footer_layout.setSpacing(8 if density_mode == "wide" else 6)
    if hasattr(window, "btn_idle_feedback"):
        idle_secondary_height = control_height + 4
        idle_support_action_width = 120 if density_mode == "wide" else (108 if density_mode == "compact" else 100)
        window.btn_idle_feedback.setMinimumWidth(idle_support_action_width)
        window.btn_idle_feedback.setMaximumWidth(16777215 if density_mode != "narrow" else idle_action_width)
        window.btn_idle_feedback.setMinimumHeight(idle_secondary_height)
        window.btn_idle_feedback.setMaximumHeight(idle_secondary_height)
    for button in [getattr(window, "btn_idle_manual", None), getattr(window, "btn_idle_donate", None)]:
        if button:
            idle_secondary_height = control_height + 4
            idle_support_action_width = 120 if density_mode == "wide" else (108 if density_mode == "compact" else 100)
            button.setMinimumWidth(idle_support_action_width)
            button.setMaximumWidth(16777215 if density_mode != "narrow" else idle_action_width)
            button.setMinimumHeight(idle_secondary_height)
            button.setMaximumHeight(idle_secondary_height)
    if hasattr(window, "idle_support_card"):
        support_min_height = idle_primary_height + (92 if density_mode == "wide" else (88 if density_mode == "compact" else 108))
        window.idle_support_card.setMinimumHeight(support_min_height)
        window.idle_support_card.setMaximumHeight(16777215)

    for label in [getattr(window, "lbl_zoom", None), getattr(window, "lbl_page", None)]:
        if label:
            label.setMinimumHeight(control_height)
            label.setMaximumHeight(control_height)
            label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            label.setStyleSheet(
                f"""
                QLabel#toolbarMeta {{
                    color: {theme["text"]};
                    background-color: {theme["hover"]};
                    border: 1px solid {theme["border"]};
                    border-radius: 9px;
                    padding: 4px 10px;
                    font-size: {m.meta_font_size}px;
                    font-weight: 700;
                    min-width: 54px;
                }}
                """
            )
    if hasattr(window, "lbl_batch_result_meta"):
        window.lbl_batch_result_meta.setMinimumHeight(max(28, control_height - 4))
        window.lbl_batch_result_meta.setMaximumHeight(max(28, control_height - 4))
    if hasattr(window, "lbl_batch_result_hint"):
        window.lbl_batch_result_hint.setMinimumHeight(max(28, control_height - 4))
        window.lbl_batch_result_hint.setMaximumHeight(max(28, control_height - 4))
    batch_filter_height = max(28, control_height - 4)
    batch_filter_width = 96 if density_mode == "wide" else (88 if density_mode == "compact" else 80)
    for button in [
        getattr(window, "btn_batch_filter_all", None),
        getattr(window, "btn_batch_filter_success", None),
        getattr(window, "btn_batch_filter_failed", None),
    ]:
        if button:
            button.setMinimumHeight(batch_filter_height)
            button.setMaximumHeight(batch_filter_height)
            button.setMinimumWidth(batch_filter_width)
    batch_action_width = 168 if density_mode == "wide" else (154 if density_mode == "compact" else 140)
    for button in getattr(window, "batch_action_buttons", []):
        if button:
            button.setMinimumWidth(batch_action_width)


def _typography(window, m):
    density_mode = m.density_mode
    theme = Theme.LIGHT
    control_height = m.button_height
    if hasattr(window, "lbl_workbench_title"):
        window.lbl_workbench_title.setStyleSheet(
            f"color: {theme['text']}; font-size: {m.title_font_size}px; font-weight: 700; background-color: transparent;"
        )
    for label in [getattr(window, "lbl_batch_title", None), getattr(window, "lbl_merge_title", None)]:
        if label:
            label.setStyleSheet(
                f"color: {theme['text']}; font-size: {m.title_font_size + 3}px; font-weight: 700; background-color: transparent;"
            )
    for label in [
        getattr(window, "lbl_workbench_subtitle", None),
        getattr(window, "lbl_batch_subtitle", None),
        getattr(window, "lbl_merge_subtitle", None),
    ]:
        if label:
            label.setStyleSheet(
                f"color: {theme['text_secondary']}; font-size: {m.subtitle_font_size}px; line-height: 1.7; background-color: transparent;"
            )
    for label in [
        getattr(window, "lbl_batch_meta", None),
        getattr(window, "lbl_batch_current_file", None),
        getattr(window, "lbl_merge_meta", None),
        getattr(window, "lbl_idle_tip", None),
        getattr(window, "lbl_idle_drop_hint", None),
    ]:
        if label:
            label.setStyleSheet(
                f"color: {theme['text_secondary'] if label in (getattr(window, 'lbl_idle_tip', None), getattr(window, 'lbl_idle_drop_hint', None)) else theme['text']}; font-size: {m.subtitle_font_size}px; line-height: 1.7; background-color: transparent;"
            )
    if hasattr(window, "lbl_idle_section"):
        window.lbl_idle_section.setStyleSheet(
            f"color: {theme['text']}; font-size: {max(12, m.title_font_size - 1)}px; font-weight: 700; background-color: transparent;"
        )
    if hasattr(window, "lbl_idle_section_hint"):
        window.lbl_idle_section_hint.setStyleSheet(
            f"color: {theme['text_secondary']}; font-size: {max(10, m.subtitle_font_size - 1)}px; font-weight: 600; background-color: transparent;"
        )
    for label in [getattr(window, "lbl_idle_offline_badge", None), getattr(window, "lbl_idle_auto_badge", None)]:
        if label:
            label.setStyleSheet(
                f"color: {theme['primary']}; background-color: #E9F1FB; border: 1px solid {theme['border']}; border-radius: 9px; padding: 4px 9px; font-size: {max(10, m.subtitle_font_size - 1)}px; font-weight: 700;"
            )
    if hasattr(window, "lbl_idle_section_hint"):
        window.lbl_idle_section_hint.setVisible(density_mode != "narrow")
    if hasattr(window, "lbl_idle_auto_badge"):
        window.lbl_idle_auto_badge.setVisible(density_mode == "wide")
    if hasattr(window, "lbl_idle_drop_hint"):
        window.lbl_idle_drop_hint.setText(
            "支持直接拖拽到窗口，系统会自动分流" if density_mode == "wide"
            else ("支持直接拖拽到窗口" if density_mode == "compact" else "支持拖拽到窗口")
        )
    if hasattr(window, "lbl_idle_start_title"):
        window.lbl_idle_start_title.setStyleSheet(
            f"color: {theme['text']}; font-size: {max(12, m.title_font_size - 1)}px; font-weight: 700; background-color: transparent;"
        )
    if hasattr(window, "lbl_idle_start_text"):
        window.lbl_idle_start_text.setStyleSheet(
            f"color: {theme['text_secondary']}; font-size: {max(10, m.subtitle_font_size - 1)}px; line-height: 1.6; background-color: transparent;"
        )
    if hasattr(window, "lbl_idle_support_text"):
        window.lbl_idle_support_text.setStyleSheet(
            f"color: {theme['text']}; font-size: {max(11, m.subtitle_font_size)}px; font-weight: 600; line-height: 1.5; background-color: transparent;"
        )
    if hasattr(window, "lbl_idle_support_meta"):
        window.lbl_idle_support_meta.setStyleSheet(
            f"color: {theme['text_secondary']}; font-size: {max(10, m.subtitle_font_size - 1)}px; font-weight: 600; line-height: 1.5; background-color: transparent;"
        )
    if hasattr(window, "lbl_idle_support_email"):
        window.lbl_idle_support_email.setStyleSheet(
            f"color: {theme['primary']}; font-size: {max(10, m.subtitle_font_size - 1)}px; font-weight: 600; background-color: transparent;"
        )
    if hasattr(window, "lbl_idle_support_note"):
        window.lbl_idle_support_note.setStyleSheet(
            f"color: {theme['text_secondary']}; font-size: {max(10, m.subtitle_font_size - 1)}px; line-height: 1.6; background-color: transparent;"
        )
    if hasattr(window, "btn_idle_settings"):
        window.btn_idle_settings.setMinimumHeight(control_height)
        window.btn_idle_settings.setMaximumHeight(control_height)
        window.btn_idle_settings.setMinimumWidth(112 if density_mode == "wide" else 96)
    if hasattr(window, "btn_idle_feedback"):
        window.btn_idle_feedback.setMinimumHeight(control_height)
        window.btn_idle_feedback.setMaximumHeight(control_height)
        window.btn_idle_feedback.setMinimumWidth(112 if density_mode == "wide" else 96)
    if hasattr(window, "btn_idle_manual"):
        window.btn_idle_manual.setMinimumHeight(control_height)
        window.btn_idle_manual.setMaximumHeight(control_height)
        window.btn_idle_manual.setMinimumWidth(112 if density_mode == "wide" else 96)
    if hasattr(window, "btn_idle_donate"):
        window.btn_idle_donate.setMinimumHeight(control_height)
        window.btn_idle_donate.setMaximumHeight(control_height)
        window.btn_idle_donate.setMinimumWidth(112 if density_mode == "wide" else 96)
    if hasattr(window, "btn_workbench_feedback"):
        window.btn_workbench_feedback.setMinimumHeight(control_height)
        window.btn_workbench_feedback.setMaximumHeight(control_height)
        window.btn_workbench_feedback.setMinimumWidth(112 if density_mode == "wide" else 96)
    if hasattr(window, "lbl_workbench_focus"):
        window.lbl_workbench_focus.setStyleSheet(
            f"""
            QLabel#workbenchFocus {{
                background-color: #E9F1FB;
                color: {theme["primary"]};
                border: 1px solid {theme["border"]};
                border-radius: 14px;
                padding: 6px 12px;
                font-size: {m.chip_font_size}px;
                font-weight: 700;
            }}
            """
        )
    for label in getattr(window, "workbench_guidance_labels", []):
        label.setStyleSheet(
            f"""
            QLabel#workbenchHintTag {{
                background-color: #FBFCFE;
                color: {theme["text"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 7px 12px;
                font-size: {m.chip_font_size}px;
                font-weight: 700;
            }}
            """
        )
    if hasattr(window, "info_bar"):
        window.info_bar.setStyleSheet(
            f"""
            QLabel#contextMessage {{
                background-color: {theme["info_bar"]};
                color: {theme["text_secondary"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 8px 12px;
                font-weight: 600;
                font-size: {m.subtitle_font_size}px;
            }}
            """
        )
    for label in [getattr(window, "lbl_word_original_header", None), getattr(window, "lbl_word_replaced_header", None)]:
        if label:
            label.setStyleSheet(
                f"""
                QLabel#wordCompareLabel {{
                    color: {theme['text_secondary']};
                    background-color: {theme['hover']};
                    border: 1px solid {theme['border']};
                    border-radius: 10px;
                    padding: 3px 10px;
                    font-size: {max(11, m.compare_header_font_size - 1)}px;
                    font-weight: 600;
                }}
                """
            )
    for label in [
        getattr(window, "lbl_batch_log_hint", None),
        getattr(window, "lbl_batch_summary_hint", None),
        getattr(window, "lbl_batch_result_hint", None),
    ]:
        if label:
            label.setStyleSheet(
                f"color: {theme['text_secondary']}; font-size: {m.subtitle_font_size}px; font-weight: 700; background-color: transparent;"
            )
    if hasattr(window, "batch_summary_browser"):
        window.batch_summary_browser.setStyleSheet(
            f"""
            QTextBrowser#batchSummaryBrowser {{
                background-color: #FCFDFF;
                color: {theme["text"]};
                border: 1px solid #E4EBF3;
                border-radius: 15px;
                padding: 12px;
                font-size: {m.subtitle_font_size}px;
                line-height: 1.7;
            }}
            """
        )
    if hasattr(window, "batch_result_table"):
        window.batch_result_table.setStyleSheet(
            f"""
            QTableWidget#batchResultTable {{
                background-color: {theme["surface"]};
                color: {theme["text"]};
                border: 1px solid #E4EBF3;
                border-radius: 15px;
                gridline-color: transparent;
                padding: 6px;
                font-size: {m.subtitle_font_size}px;
            }}
            QTableWidget#batchResultTable::item {{
                padding: 8px 10px;
                border-bottom: 1px solid #E9EEF5;
            }}
            QTableWidget#batchResultTable QHeaderView::section {{
                background-color: #F7FAFD;
                color: {theme["text_secondary"]};
                border: none;
                border-bottom: 1px solid #E4EBF3;
                padding: 8px 10px;
                font-size: {max(11, m.subtitle_font_size - 1)}px;
                font-weight: 700;
            }}
            """
        )
        window.batch_result_table.verticalHeader().setDefaultSectionSize(m.batch_result_row_height)
        window.batch_result_table.horizontalHeader().setFixedHeight(m.batch_result_row_height - 2)
    if hasattr(window, "lbl_batch_result_meta"):
        window.lbl_batch_result_meta.setStyleSheet(
            f"color: {theme['text_secondary']}; font-size: {max(11, m.subtitle_font_size - 1)}px; font-weight: 600; background-color: transparent;"
        )
    if hasattr(window, "progress"):
        window.progress.setFixedHeight(m.progress_height)
    if hasattr(window, "btn_cancel_scan"):
        window.btn_cancel_scan.setFixedSize(m.cancel_width, m.progress_height)
        # cp66: 随密度同步专用紧凑样式（通用 secondary 样式会裁切文字）
        window.btn_cancel_scan.setStyleSheet(window._get_cancel_scan_button_style(m.progress_height))
