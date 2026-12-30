# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A single optional export choice with a text-free hidden-content inventory."""
from PyQt6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QLabel, QRadioButton,
                             QDialogButtonBox, QButtonGroup, QMessageBox)
from PyQt6.QtCore import Qt

from privacyguard.utils.pdf_inventory import inventory_pdf, inventory_summary
from privacyguard.utils.pdf_exposure import raster_reason


class PdfExportOptionsDialog(QDialog):
    def __init__(self, counts, parent=None, *, require_image=""):
        super().__init__(parent)
        from privacyguard.ui.office_style import apply_office_style
        apply_office_style(self)
        self.setWindowTitle("PDF 导出方式")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        label = QLabel("页面之外发现以下内容：\n" + inventory_summary(counts))
        label.setWordWrap(True)
        layout.addWidget(label)
        if require_image:
            reason = QLabel(require_image)
            reason.setWordWrap(True)
            layout.addWidget(reason)
        self.group = QButtonGroup(self)
        for i, (text, detail) in enumerate((
            ("保持版式（默认）", "会保留裁边外的原文和文档属性等附加内容。含可见批注或疑似覆盖的页面可能转为图片。"),
            ("清理隐藏信息", "清除裁边外内容、属性、链接、附件和自动动作，保留内部书签。复杂页面建议选纯图。"),
            ("纯图导出", "只保留遮罩后的可见页面，不能选字，体积可能增大。"),
        )):
            button = QRadioButton(text)
            button.setChecked(i == (2 if require_image else 0))
            button.setEnabled(not require_image or i == 2)
            self.group.addButton(button, i)
            layout.addWidget(button)
            description = QLabel(detail)
            description.setWordWrap(True)
            layout.addWidget(description)
        note = QLabel("可见批注会按外观保留，半透明笔迹仍可能透字，请用遮罩补盖。纯图不保留书签、表单值、附件及数字签名。任何修改都可能使原数字签名失效。导出前请核对敏感内容。")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty("pgRole", "primary")
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


def confirm_output_permissions(parent):
    """Warn only if this output would drop protection present in the source."""
    opening = bool(parent.pdf_open_password)
    editing = bool(parent.pdf_edit_password)
    lost = []
    if getattr(parent, "_source_restricted", False) and not editing:
        lost.append("原件的编辑或复制限制不会保留")
    if getattr(parent, "_source_had_password", False) and not opening:
        lost.append("打开文件将无需密码")
    if not lost:
        return True
    summary = ("需要打开密码" if opening else "无需打开密码") + "，" + (
        "设有编辑密码" if editing else "未设置编辑密码")
    answer = QMessageBox.question(
        parent, "请核对导出权限", f"成品{summary}。\n{'。'.join(lost)}。\n"
        "如需更改，请返回工具栏的密码设置。继续保存吗？",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
    return answer == QMessageBox.StandardButton.Yes


def choose_pdf_export_policy(parent, document, selected_filter="", *, masks=None):
    counts = inventory_pdf(document)
    # Normal exports with no extra objects keep the familiar one-dialog flow.
    if not any(counts.values()) and "更多" not in selected_filter:
        return "preserve", "隐藏部件清点（保持版式，未净化附加内容）：\n" + inventory_summary(counts)
    reason = ""
    if counts["forms"] or counts["alternate"]:
        if masks is None:
            from privacyguard.utils.helpers_pdf import effective_pdf_export_masks
            masks = effective_pdf_export_masks(getattr(parent, "page_data", {}))
        reason = raster_reason(document, masks, counts)
    dialog = PdfExportOptionsDialog(counts, parent, require_image=reason)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        choice = dialog.group.checkedId()
        if choice not in (0, 1, 2) or (reason and choice != 2):
            return None, ""
        policy = ("preserve", "sanitize", "raster")[choice]
    finally:
        dialog.deleteLater()
    if policy == "raster" and counts["forms"]:
        reply = QMessageBox.question(parent, "纯图输出不含表单值", "表单值未纳入原页面脱敏，纯图输出将不保留这些值。是否继续？",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                     QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return None, ""
    return policy, "隐藏部件清点（导出前）：\n" + inventory_summary(counts) + "\n处理方式：" + {"preserve": "保持版式，附加内容未净化", "sanitize": "清理隐藏信息", "raster": "纯图重建，不复制原对象"}[policy]


def confirm_pdf_text_warnings(parent, pages, accepted_pages):
    """Ask once, before the verified temporary file replaces the destination."""
    shown = "、".join(str(page) for page in pages[:10])
    location = f"第 {shown} 页" if len(pages) <= 10 else f"第 {shown} 页等 {len(pages)} 页"
    reasons = getattr(pages, "reasons", {})
    notes = sorted({note for group in reasons.values() for note in group})
    detail = "。".join(notes) if notes else "遮罩区域检测到额外文字，可能仍有原文"
    dialog = QMessageBox(QMessageBox.Icon.Warning, "导出复查提醒",
                         f"{location}需要复核。\n{detail}。"
                         "\n你可以返回复核，或保存当前结果。", parent=parent)
    go_back = dialog.addButton("返回复核", QMessageBox.ButtonRole.RejectRole)
    proceed = dialog.addButton("仍然导出", QMessageBox.ButtonRole.AcceptRole)
    dialog.setDefaultButton(go_back)
    dialog.setEscapeButton(go_back)
    cursor = QApplication.overrideCursor()
    waiting = cursor is not None and cursor.shape() == Qt.CursorShape.WaitCursor
    if waiting:
        QApplication.restoreOverrideCursor()
    try:
        dialog.exec()
        if dialog.clickedButton() is proceed:
            accepted_pages.extend(pages)
            return True
        return False
    finally:
        if waiting:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        dialog.deleteLater()
