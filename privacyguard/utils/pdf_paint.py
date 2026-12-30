# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Read-only paint order and paths in displayed coordinates, including /Rotate."""
import fitz


def native_page(page):
    source = page.this
    return source.super() if isinstance(source, fitz.mupdf.PdfPage) else source


def paint_log(page, *, annotations=False):
    """Avoid the public helper's temporary /Rotate rewrite on the source page."""
    mu = fitz.mupdf
    ops = []
    device = fitz.JM_new_bbox_device(ops, False)
    try:
        run = mu.fz_run_page if annotations else mu.fz_run_page_contents
        run(native_page(page), device, mu.FzMatrix(), mu.FzCookie())
    finally:
        mu.fz_close_device(device)
    return ops


def display_drawings(page):
    """Use the pinned PyMuPDF line-art device without mutating page.rotation."""
    return fitz.extra.get_cdrawings(native_page(page), False, None, None)
