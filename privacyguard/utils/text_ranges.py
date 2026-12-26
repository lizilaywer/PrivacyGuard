# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Resolve text coverage separately from the precedence of a replacement."""
from .export_transaction import ExportValidationError


def merge_ranges(text, matches, *, strict=True):
    """Merge overlapping intervals transitively. Input order sets label priority."""
    ordered = []
    for rank, match in enumerate(matches):
        start, end = match.get("start"), match.get("end")
        if not (type(start) is int and type(end) is int and 0 <= start < end <= len(text)):
            if strict:
                raise ExportValidationError("选区超出 Word 原文，请重新选择后再保存。")
            continue
        if strict and match.get("text", text[start:end]) != text[start:end]:
            raise ExportValidationError("Word 内容已变化，请重新扫描后导出。")
        ordered.append((start, end, rank, match))
    result = []
    winner = -1
    for left, right, rank, match in sorted(ordered):
        if not result or left >= result[-1]["end"]:
            result.append(dict(match))
            winner = rank
            continue
        previous = result[-1]
        start, end = previous["start"], max(previous["end"], right)
        chosen = previous
        if rank < winner:
            chosen, winner = match, rank
        merged = dict(chosen, start=start, end=end, text=text[start:end])
        if (previous.get("conflict") or match.get("conflict")
                or previous.get("replacement") != match.get("replacement")):
            merged["conflict"] = True
        result[-1] = merged
    return result
