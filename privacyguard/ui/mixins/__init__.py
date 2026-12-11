# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

from .word_preview_mixin import WordPreviewMixin
from .page_view_mixin import PageViewMixin
from .settings_layout_mixin import SettingsLayoutMixin
from .settings_actions_mixin import SettingsActionsMixin
from .crop_mixin import CropMixin
from .extract_mixin import ExtractMixin
from .bookmark_mixin import BookmarkMixin  # cp_bookmark: 书签栏协调层

__all__ = [
    "WordPreviewMixin",
    "PageViewMixin",
    "SettingsLayoutMixin",
    "SettingsActionsMixin",
    "CropMixin",
    "ExtractMixin",
    "BookmarkMixin",
]
