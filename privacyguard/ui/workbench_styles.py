# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""工作台配色与尺寸样式。缓存只保存固定主题生成的样式文本。"""

from functools import lru_cache

from theme import Theme
from privacyguard.ui.office_style import button_rules, progress_rules, shell_rules


def file_dialog_style():
    """获取文件对话框样式（v36.2: 使用系统默认按钮样式确保跨平台可读性）"""
    return f"""
        QFileDialog {{
            background-color: #FFFFFF;
            color: {Theme.LIGHT['text']};
            font-family: {Theme.FONT_FAMILY};
            font-size: 12px;
        }}
        QFileDialog QLabel {{ color: #1D1D1F; }}
        /* 按钮使用系统默认样式，确保跨平台可读性 */
        /* macOS/Windows 会自动应用适合的按钮颜色 */
        QFileDialog QListView, QFileDialog QTreeView {{
            background-color: #FFFFFF;
            color: {Theme.LIGHT['text']};
            border: 1px solid {Theme.LIGHT['outline']};
        }}
        QFileDialog QListView::item:selected, QFileDialog QTreeView::item:selected {{
            background-color: {Theme.LIGHT['primary']};
            color: white;
        }}
        QFileDialog QComboBox {{
            background-color: #FFFFFF;
            color: {Theme.LIGHT['text']};
            border: 1px solid {Theme.LIGHT['outline']};
            padding: 4px;
        }}
        QFileDialog QLineEdit {{
            background-color: #FFFFFF;
            color: {Theme.LIGHT['text']};
            border: 1px solid {Theme.LIGHT['outline']};
            padding: 4px;
        }}
    """


def cancel_scan_button_style(height):
    """cp66: 进度条右侧“取消”按钮专用紧凑样式。

    按钮与进度条同高（24-28px 固定），通用 secondary 样式的上下
    padding（≈4-7px）叠加 13px 字号会超出固定高度，导致“取消”二字
    上下被裁切；此处上下 padding 归零、字号随高度收敛，保证垂直居中完整显示。
    """
    font_size = 12 if height <= 26 else 13
    return button_rules(role="danger") + f"QPushButton {{ padding: 0px 8px; font-size: {font_size}px; }}"


def button_style(style_type, metrics):
    """同一档 DPI 和内边距共用一组按钮样式。"""
    button_font_size = metrics.get("button_font_size", 13)
    button_padding_v = metrics.get("button_padding_v", 7)
    button_padding_h = metrics.get("button_padding_h", 14)
    icon_font_size = metrics.get("icon_font_size", 14)
    icon_padding_v = metrics.get("icon_padding_v", 4)
    icon_padding_h = metrics.get("icon_padding_h", 8)
    icon_min = metrics.get("icon_min", 28)
    variants = _button_variants(
        button_font_size, button_padding_v, button_padding_h,
        icon_font_size, icon_padding_v, icon_padding_h, icon_min,
    )
    return variants.get(style_type, variants["primary"])


@lru_cache(maxsize=8)
def _button_variants(
        button_font_size, button_padding_v, button_padding_h,
        icon_font_size, icon_padding_v, icon_padding_h, icon_min,
):
    # cp61 共用圆角焦点和按钮状态。兼容原 success 名称，识别用浅蓝，导出用实蓝。
    size = f"QPushButton {{ padding: {button_padding_v}px {button_padding_h}px; font-size: {button_font_size}px; }}"
    icon = (f"QPushButton {{ padding: {icon_padding_v}px {icon_padding_h}px; min-width: {icon_min}px; "
            f"min-height: {icon_min}px; font-size: {icon_font_size}px; }}")
    special = "".join(
        button_rules(f"QPushButton#{name}", "emphasis")
        + f"QPushButton#{name} {{ padding: 3px 7px; font-size: {button_font_size}px; }}"
        for name in ("toolbarExtractButton", "toolbarCropButton")
    )
    return {
        "primary": button_rules(role="primary") + size,
        "secondary": button_rules() + size,
        "success": button_rules(role="emphasis") + size,
        "danger": button_rules(role="danger") + size,
        "icon": button_rules(role="quiet") + icon,
        "toggle": button_rules(role="quiet") + size + special,
    }


def apply_light_theme(window):
    """应用浅色主题样式（v35.1: Windows 强制浅色主题）"""

    theme = Theme.LIGHT

    # 主窗口背景样式（确保整体色调统一）
    window.setStyleSheet(f"""
        QMainWindow {{
            background-color: {theme["background"]};
            color: {theme["text"]};
            font-family: {Theme.FONT_FAMILY};
        }}
        QWidget#appRoot {{
            background-color: {theme["background"]};
            color: {theme["text"]};
            font-family: {Theme.FONT_FAMILY};
        }}
        QLabel {{
            background-color: transparent;
            color: {theme["text"]};
        }}
        QPushButton {{
            outline: none;
        }}
        QToolButton {{
            outline: none;
        }}
    """ + file_dialog_style() + shell_rules())

    # 统一上下文条
    if hasattr(window, "workbench_panel"):
        window.workbench_panel.setStyleSheet(
            f"""
            QFrame#workbenchPanel {{
                background-color: {theme["surface"]};
                border-bottom: 1px solid {theme["border"]};
            }}
            QLabel#workbenchTitle {{
                color: {theme["text"]};
                font-size: 16px;
                font-weight: 700;
                background-color: transparent;
            }}
            QLabel#workbenchSubtitle {{
                color: {theme["text_secondary"]};
                font-size: 11px;
                line-height: 1.4;
                background-color: transparent;
            }}
            QLabel#workbenchFocus {{
                background-color: {theme["hover"]};
                color: {theme["primary"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 5px 12px;
                font-size: 11px;
                font-weight: 700;
            }}
            QLabel#workbenchHintTag {{
                background-color: {theme["info_bar"]};
                color: {theme["text"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 7px 12px;
                font-size: 11px;
                font-weight: 700;
            }}
            QLabel#contextMessage {{
                background-color: {theme["info_bar"]};
                color: {theme["text_secondary"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 7px 12px;
                font-weight: 600;
                font-size: {Theme.FONT_SIZE_SMALL}px;
            }}
            """
        )

    # 工具栏
    window.toolbar.setStyleSheet(f"""
        QFrame#toolbarRoot {{
            background-color: {theme["surface"]};
            border-bottom: 1px solid {theme["border"]};
        }}
        QFrame#toolbarGroup, QFrame#toolbarGroupStrong, QFrame#toolbarUtilityGroup {{
            background-color: transparent;
            border: none;
        }}
        QFrame#toolbarUtilityGroup {{
            background-color: transparent;
            border: none;
        }}
        QFrame#toolbarDivider {{
            background-color: {theme["border"]};
            border: none;
            margin-top: 6px;
            margin-bottom: 6px;
        }}
    """)

    if hasattr(window, "lbl_mode_badge"):
        window.lbl_mode_badge.setStyleSheet(
            f"""
            QLabel#modeBadge {{
                background-color: {theme["hover"]};
                color: {theme["primary"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 6px 12px;
                font-size: {Theme.FONT_SIZE_SMALL}px;
                font-weight: 700;
            }}
            """
        )
    if hasattr(window, "main_container"):
        window.main_container.setStyleSheet(
            f"""
            QWidget#mainContainer {{
                background-color: {theme["scroll_area"]};
            }}
            QFrame#batchWorkspaceCard, QFrame#mergeWorkspaceCard {{
                background-color: {theme["surface"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
            }}
            QFrame#batchDetailSection {{
                background-color: {theme["info_bar"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
            }}
            QFrame#previewWorkspaceCard {{
                background-color: {theme["scroll_area"]};
                border: none;
                border-radius: 10px;
            }}
            QWidget#previewStage {{
                background-color: transparent;
                border: none;
            }}
            QWidget#wordPreviewShell {{
                background-color: #FFFFFF;
                border: 1px solid {theme["border"]};
                border-radius: 10px;
            }}
            QLabel#pdfPageCanvas {{
                background-color: transparent;
                border: none;
                border-radius: 0px;
            }}
            QLabel#workspaceTitle, QLabel#batchTitle {{
                color: {theme["text"]};
                font-size: 20px;
                font-weight: 700;
                background-color: transparent;
                border: none;
                padding: 0;
            }}
            QLabel#workspaceSubtitle, QLabel#batchSubtitle {{
                color: {theme["text_secondary"]};
                font-size: 12px;
                line-height: 1.7;
                background-color: transparent;
                border: none;
                padding: 0;
            }}
            QLabel#workspaceHint, QLabel#batchMeta, QLabel#batchCurrentFile {{
                color: {theme["text"]};
                font-size: 12px;
                line-height: 1.7;
                background-color: transparent;
                border: none;
                padding: 0;
            }}
            QFrame#batchStepCard, QFrame#batchMetricCard {{
                background-color: #FCFDFF;
                border: 1px solid {theme["border"]};
                border-radius: 10px;
            }}
            QLabel#batchStepTitle {{
                color: {theme["text"]};
                font-size: 12px;
                font-weight: 700;
                background-color: transparent;
            }}
            QLabel#batchStepNote, QLabel#batchMetricNote {{
                color: {theme["text_secondary"]};
                font-size: 11px;
                line-height: 1.6;
                background-color: transparent;
            }}
            QLabel#batchMetricTitle {{
                color: {theme["text_secondary"]};
                font-size: 11px;
                font-weight: 700;
                background-color: transparent;
            }}
            QLabel#batchMetricValue {{
                color: {theme["text"]};
                font-size: 18px;
                font-weight: 700;
                background-color: transparent;
            }}
            QLabel#batchStageBadge {{
                background-color: #FFF6EA;
                color: {theme["warning"]};
                border: 1px solid #F0DFC4;
                border-radius: 10px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 700;
            }}
            QLabel#batchLogHint, QLabel#batchSectionLabel {{
                color: {theme["text_secondary"]};
                font-size: 12px;
                font-weight: 700;
                background-color: transparent;
            }}
            QLabel#batchResultMeta {{
                color: {theme["text_secondary"]};
                font-size: 12px;
                font-weight: 600;
                background-color: transparent;
            }}
            QTableWidget#batchResultTable {{
                background-color: #FFFFFF;
                color: {theme["text"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                gridline-color: transparent;
                padding: 6px;
            }}
            QTableWidget#batchResultTable::item {{
                padding: 10px 12px;
                border-bottom: 1px solid {theme["border"]};
            }}
            QTableWidget#batchResultTable QHeaderView::section {{
                background-color: {theme["info_bar"]};
                color: {theme["text_secondary"]};
                border: none;
                border-bottom: 1px solid {theme["border"]};
                padding: 8px 10px;
                font-size: 11px;
                font-weight: 700;
            }}
            QListWidget#batchLogList {{
                background-color: #FFFFFF;
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 6px;
                outline: none;
            }}
            QListWidget#batchLogList::item {{
                padding: 10px 12px;
                border-bottom: 1px solid {theme["border"]};
                color: {theme["text"]};
            }}
            QListWidget#batchLogList::item:selected {{
                background-color: transparent;
                color: {theme["text"]};
            }}
            QTextBrowser#batchSummaryBrowser {{
                background-color: #FFFFFF;
                color: {theme["text"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 12px;
                font-size: 12px;
                line-height: 1.7;
            }}
            """
        )

    # 滚动区域
    window.scroll.setStyleSheet(window.scroll_style.format(theme["scroll_area"]))

    # Word 双栏预览头部（紧凑样式）
    if hasattr(window, "word_compare_header"):
        window.word_compare_header.setStyleSheet("""
            QFrame#wordCompareHeader {
                background-color: transparent;
                border: none;
            }
        """)
    if hasattr(window, "lbl_word_original_header"):
        window.lbl_word_original_header.setStyleSheet(
            f"""
            QLabel#wordCompareLabel {{
                color: {theme['text_secondary']};
                background-color: {theme["info_bar"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: 700;
            }}
            """
        )
    if hasattr(window, "lbl_word_replaced_header"):
        window.lbl_word_replaced_header.setStyleSheet(
            f"""
            QLabel#wordCompareLabel {{
                color: {theme['text_secondary']};
                background-color: {theme["info_bar"]};
                border: 1px solid {theme["border"]};
                border-radius: 10px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: 700;
            }}
            """
        )
    if hasattr(window, "word_header_divider"):
        window.word_header_divider.setStyleSheet("background-color: transparent; border: none;")

    for toggle_btn in [window.rb_black, window.rb_white, window.cb_page_view]:
        window._apply_button_variant(toggle_btn, "toggle")

    window._refresh_toolbar_more_button_style()

    # 进度条
    window.progress.setStyleSheet(progress_rules())
    window._refresh_mode_badge()
    window._refresh_word_compare_toggle()
    window._refresh_workbench_context()


def apply_grid_style(container):
    t = Theme.LIGHT
    container.setStyleSheet(button_rules("QFrame#pageOpsSidebar QPushButton", "quiet") + f"""
        QFrame#pageOpsSidebar {{ background: {t['surface']}; border-right: 1px solid {t['border']}; }}
        QWidget#pageGridContent {{ background: {t['scroll_area']}; }}
        QFrame#pageGridCard {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; }}
        QFrame#pageGridCard[selected="true"] {{ border: 2px solid {t['primary']}; background: {t['hover']}; }}
        QLabel#pageGridPageLabel {{ color: {t['text_secondary']}; font-size: 11px; background: transparent; }}
    """)
