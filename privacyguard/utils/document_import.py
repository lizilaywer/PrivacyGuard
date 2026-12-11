# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Lightweight input checks before discarding an existing workspace."""

from pathlib import Path
from zipfile import BadZipFile, ZipFile

import fitz
from PIL import Image

from .security import validate_safe_path
from .word_crypto import is_encrypted_docx


def check_import_candidate(path, kind):
    safe, reason = validate_safe_path(str(path))
    if not safe:
        raise ValueError(reason)
    if not Path(path).is_file():
        raise ValueError("所选文件不存在或不是普通文件。")
    try:
        if kind == "pdf":
            with fitz.open(path) as document:
                if not document.is_pdf or not len(document):
                    raise ValueError
        elif kind == "docx" and not is_encrypted_docx(path):
            with ZipFile(path) as package:
                package.getinfo("[Content_Types].xml")
                package.getinfo("_rels/.rels")
        elif kind == "image":
            with Image.open(path):
                pass
    except (OSError, KeyError, ValueError, RuntimeError, BadZipFile,
            Image.DecompressionBombError, fitz.mupdf.FzErrorBase) as error:
        raise ValueError("所选文件损坏、不完整或与扩展名不符，当前工作台没有切换。") from error
