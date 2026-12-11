# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""UI 面板模块（独立 QWidget 子类，按 AGENTS.md 铁律规则3）。"""
from .extract_side_panel import ExtractSidePanel
from .bookmark_side_panel import BookmarkSidePanel  # cp_bookmark: 书签栏面板

__all__ = ["ExtractSidePanel", "BookmarkSidePanel"]
