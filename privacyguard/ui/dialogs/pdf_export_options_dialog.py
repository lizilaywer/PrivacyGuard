# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A single optional export choice with a text-free hidden-content inventory."""
from PyQt6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QHBoxLayout, QRadioButton,
                             QDialogButtonBox, QButtonGroup, QMessageBox, QSizePolicy)
from PyQt6.QtCore import Qt, QSize

from theme import Theme
from privacyguard.ui.sky_icons import icon
from privacyguard.utils.pdf_inventory import inventory_pdf, inventory_summary
from privacyguard.utils.pdf_exposure import raster_reason
from .form_chrome import form, action, label


def _export_rules():
    t = Theme.LIGHT
    return f"""
        #exportInventory {{ border: 1px solid #F6D49A; border-radius: 9px; color: #8A530F;
                            padding: 14px 14px; background: #FFF7E6; }}
        QRadioButton#policyCard {{ border: 1px solid {t['border']}; border-radius: 10px;
                                 padding-left: 14px; background: {t['surface']}; }}
        QRadioButton#policyCard::indicator {{
            width: 14px; height: 14px; border-radius: 8px; border: 1px solid {t['text_secondary']};
            background: {t['surface']};
        }}
        QRadioButton#policyCard::indicator:checked {{
            width: 8px; height: 8px; border: 4px solid {t['primary']};
        }}
        QRadioButton#policyCard::indicator:disabled {{ border-color: {t['outline']}; }}
        QRadioButton#policyCard:hover:enabled {{ border-color: {t['primary']}; }}
        QRadioButton#policyCard:checked {{ border-color: {t['primary']}; background: #F0F5FF; }}
        QRadioButton#policyCard:focus {{ border: 2px solid {t['primary']}; }}
        QRadioButton#policyCard:disabled {{ background: {t['disabled']}; }}
        QRadioButton#policyCard QLabel:disabled {{ color: {t['text_secondary']}; }}
    """


class _PolicyCard(QRadioButton):
    """保留原生单选键盘语义，标题、图标、说明及空隙都可点击。"""

    def __init__(self, glyph, title, detail):
        super().__init__()
        self.setObjectName("policyCard")
        self.setAccessibleName(title)
        self.setAccessibleDescription(detail)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        sizing = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        sizing.setHeightForWidth(True)
        self.setSizePolicy(sizing)
        self.setMinimumHeight(76)
        row = QHBoxLayout(self)
        row.setContentsMargins(48, 10, 14, 10)
        row.setSpacing(14)
        badge = label("")
        badge.setPixmap(icon(glyph).pixmap(QSize(22, 22), self.devicePixelRatioF()))
        row.addWidget(badge)
        column = QVBoxLayout()
        column.setSpacing(5)
        column.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        heading = label(title, "formSubtitle")
        note = label(detail, wrap=True)
        note.setProperty("pgRole", "hint")
        for child in (badge, heading, note):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        column.addWidget(heading)
        column.addWidget(note)
        row.addLayout(column, 1)

    def heightForWidth(self, width):
        return max(76, self.layout().heightForWidth(width))

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        return self.layout().sizeHint().expandedTo(QSize(0, 76))

    def minimumSizeHint(self):
        return self.layout().minimumSize().expandedTo(QSize(0, 76))


class PdfExportOptionsDialog(QDialog):
    def __init__(self, counts, parent=None, *, require_image=""):
        super().__init__(parent)
        self.setWindowTitle("PDF 导出方式")
        layout, footer, _, _ = form(self, "out", 659, 567, _export_rules())
        layout.setSpacing(11)
        layout.setContentsMargins(26, 24, 26, 18)
        summary = inventory_summary(counts).replace("\n", "、")
        if any(counts.values()):
            summary = "请核对附加内容  " + summary
        if require_image:
            summary = require_image + "\n" + summary
        layout.addWidget(label(summary, "exportInventory", wrap=True))
        layout.addSpacing(6)
        self.group = QButtonGroup(self)
        for i, (glyph, title, detail) in enumerate((
            ("file", "保持版式（默认）", "保留裁边外原文和文档属性等附加内容。含可见批注或疑似覆盖的页面可能转为图片。"),
            ("eraser", "清理隐藏信息", "清除裁边外内容、属性、链接、附件和自动动作，保留内部书签。复杂页面建议选纯图。"),
            ("img", "纯图导出", "只保留遮罩后的可见页面，不能选字，体积可能增大。"),
        )):
            button = _PolicyCard(glyph, title, detail)
            self.group.addButton(button, i)
            button.setChecked(i == (2 if require_image else 0))
            button.setEnabled(not require_image or i == 2)
            layout.addWidget(button)
        layout.addSpacing(6)
        note = label("可见批注会按外观保留，半透明笔迹仍可能透字，请用遮罩补盖。纯图不保留书签、表单值、附件及数字签名。"
                     "任何修改都可能使原数字签名失效。导出前请核对敏感内容。", wrap=True)
        note.setProperty("pgRole", "hint")
        layout.addWidget(note)
        layout.addStretch()
        self.pending_passwords = None
        self.encrypt = action("文档加密", self._edit_passwords, "lock", "link")
        self.encrypt.setEnabled(hasattr(parent, "pdf_open_password") and hasattr(parent, "pdf_edit_password"))
        if self.encrypt.isEnabled():
            self._update_lock((parent.pdf_open_password, parent.pdf_edit_password))
        footer.addWidget(self.encrypt)
        footer.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save = buttons.button(QDialogButtonBox.StandardButton.Save)
        save.setProperty("pgRole", "primary")
        save.setText("保存")
        save.setIcon(icon("out", Theme.LIGHT["surface"]))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        for button in buttons.buttons():
            button.setMinimumSize(86, 36)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)

    def _edit_passwords(self):
        from .encrypt_dialog import EncryptSettingsDialog, request_output_passwords
        host = self.parentWidget()
        opening, editing = self.pending_passwords or (host.pdf_open_password, host.pdf_edit_password)
        result = request_output_passwords(EncryptSettingsDialog(self, open_pw=opening, edit_pw=editing))
        if result is not None:
            self.pending_passwords = result
            self._update_lock(result)

    def _update_lock(self, passwords):
        self.encrypt.setText("已配置加密" if any(passwords) else "文档加密")
        self.encrypt.setToolTip("与工具栏共用文档加密设置，确认本页保存后生效。")


def confirm_output_permissions(parent, *, proposed=None):
    """Warn only if this output would drop protection present in the source."""
    opening, editing = map(bool, proposed or (parent.pdf_open_password, parent.pdf_edit_password))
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
    revision = getattr(parent, "_source_revision", None)
    dialog = PdfExportOptionsDialog(counts, parent, require_image=reason)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None, ""
        choice = dialog.group.checkedId()
        if choice not in (0, 1, 2) or (reason and choice != 2):
            return None, ""
        policy = ("preserve", "sanitize", "raster")[choice]
        proposed = dialog.pending_passwords
    finally:
        dialog.pending_passwords = None
        dialog.deleteLater()
    if policy == "raster" and counts["forms"]:
        reply = QMessageBox.question(parent, "纯图输出不含表单值", "表单值未纳入原页面脱敏，纯图输出将不保留这些值。是否继续？",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                     QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return None, ""
    if proposed is not None and proposed != (parent.pdf_open_password, parent.pdf_edit_password):
        if not confirm_output_permissions(parent, proposed=proposed):
            return None, ""
        if revision is not getattr(parent, "_source_revision", None) or parent.doc is not document:
            return None, ""
        parent.pdf_open_password, parent.pdf_edit_password = proposed
        parent._refresh_encrypt_button_state()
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
