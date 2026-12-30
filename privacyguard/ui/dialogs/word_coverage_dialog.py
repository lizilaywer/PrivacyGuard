# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Show only actual unsupported Word parts, without original text."""
from PyQt6.QtWidgets import QMessageBox


def confirm_word_coverage(parent, notes):
    from privacyguard.utils.word_parts import WORD_CONFLICT
    conflicts = notes.get(WORD_CONFLICT, 0)
    unsupported = {key: value for key, value in notes.items()
                   if key not in (WORD_CONFLICT, "修订（已纳入文字扫描，保留修订结构）")}
    if not unsupported and not conflicts:
        return True
    box = QMessageBox(parent)
    box.setWindowTitle("Word 导出复核" if conflicts else "Word 附加内容需要复核")
    box.setIcon(QMessageBox.Icon.Warning)
    messages = []
    if conflicts:
        messages.append(f"有 {conflicts} 处替换文字不同，已按预览合并全部重叠范围，每处只替换一次。"
                        "优先使用 Word 替换规则，其次是手工标记和智能识别。可返回预览核对。")
    if unsupported:
        messages.append("以下内容未自动脱敏，会保留在输出文件中：\n" +
                        "\n".join(f"{key}：{value}" for key, value in unsupported.items()))
    box.setText("\n\n".join(messages))
    export = box.addButton("已检查，保留导出" if unsupported else "按预览导出", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    cancel.setText("取消")
    box.setDefaultButton(cancel)
    try:
        box.exec()
        return box.clickedButton() is export
    finally:
        box.deleteLater()
