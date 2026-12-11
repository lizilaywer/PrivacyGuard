# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
PrivacyGuard Workers 模块

v36.5: 模块化拆分
"""

from importlib import import_module

__all__ = [
    'ImageMergeWorker',
    'OCRWorker',
    'WordWorker',
    'WordBatchReplaceWorker',
    'DocSearchWorker',
]

_LAZY_IMPORTS = {
    'ImageMergeWorker': ('privacyguard.workers.image_merge', 'ImageMergeWorker'),
    'OCRWorker': ('privacyguard.workers.ocr_worker', 'OCRWorker'),
    'WordWorker': ('privacyguard.workers.word_worker', 'WordWorker'),
    'WordBatchReplaceWorker': ('privacyguard.workers.batch_replace_worker', 'WordBatchReplaceWorker'),
    'DocSearchWorker': ('privacyguard.workers.search_worker', 'DocSearchWorker'),
}


def __getattr__(name):
    if name not in _LAZY_IMPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    module_name, attr_name = _LAZY_IMPORTS[name]
    module = import_module(module_name)
    value = getattr(module, attr_name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
