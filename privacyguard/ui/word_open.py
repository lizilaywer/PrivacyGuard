# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Word 候选文档验证通过后再接管工作台，失败只清理本次创建的副本。"""
import os
import shutil
import subprocess
from zipfile import BadZipFile

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QMessageBox
from docx import Document
from docx.opc.exceptions import PackageNotFoundError

from privacyguard.utils.doc_converter import convert_doc_to_docx, convert_with_antiword, resolve_soffice_cmd
from privacyguard.utils.document_source import SourceRevision, WorkingRevision
from privacyguard.utils.exceptions import ConversionError
from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.word_crypto import decrypt_docx_to_temp, is_encrypted_docx
from privacyguard.utils.word_parts import build_word_data
from .dialogs.password_open_dialog import PasswordOpenDialog, request_credentials


def _decrypt(window, path, directory):
    # cp113: 本次解密完成后不再保留 Word 密码。
    name = os.path.basename(path)
    output = os.path.join(directory, name)
    while True:
        credentials = request_credentials(PasswordOpenDialog(window, file_name=name, file_type="word"))
        if credentials is None:
            return None, ""
        password, action = credentials
        try:
            decrypt_docx_to_temp(path, password, output)
            return output, action
        except ValueError:
            QMessageBox.warning(window, "密码错误", "密码不正确，请重试。")


def _convert(path, directory, method):
    # W10: 两个入口共用转换实现，不触碰原来正在编辑的副本。
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        if method == "libreoffice":
            return convert_doc_to_docx(path, temp_dir=directory)[0]
        return convert_with_antiword(path, temp_dir=directory)
    finally:
        QApplication.restoreOverrideCursor()


def open_word(window, fname, *, method=None):
    original = directory = None
    action = ""
    try:
        original = SourceRevision.capture(fname)
        path = fname
        if method or is_encrypted_docx(fname):
            directory = window.temp_manager.create_temp_dir()
            if method:
                path = _convert(fname, directory, method)
            else:
                path, action = _decrypt(window, fname, directory)
                if path is None:
                    return False
        revision = WorkingRevision(original, SourceRevision.capture(path)) if directory else original
        doc = Document(path)
        notes = {}
        data = build_word_data(doc, risks=notes)
        revision.verify()
        from .word_preview_resources import ensure_word_views
        ensure_word_views(window)
    except (OSError, ValueError, TypeError, KeyError, SyntaxError, PackageNotFoundError, BadZipFile,
            ExportValidationError, ConversionError, subprocess.SubprocessError, RuntimeError) as error:
        # W7: 文件损坏、转换超时等错误也不能提前清空已打开的文档。
        if method:
            QMessageBox.critical(window, "转换失败", "无法转换 .doc 文件，请尝试在 Word 中另存为 .docx 格式。")
        else:
            detail = str(error) if isinstance(error, ExportValidationError) else type(error).__name__
            QMessageBox.critical(window, "错误", f"打开 Word 文档失败: {detail}")
        return False
    else:
        window._cleanup_before_open(keep_word_views=True)
        window._cleanup_temp_file()
        window.converted_temp_dir, directory = directory, None
    finally:
        if directory and not window.temp_manager.release_dir(directory):
            window._set_info_bar_message("临时副本仍被占用，退出时将重试清理。")

    window.word_doc = doc
    window.file_path = path
    window._word_input_source_path = fname
    window._source_revision = revision
    window.doc_type = "docx"
    window._word_scan_meta = None  # W8: 不沿用上一份的完成标记
    window.word_data = data
    window._word_picture_count = sum(n for label, n in notes.items() if label.startswith("图片"))
    window.load_word_review()
    window.btn_scan.setEnabled(True)
    window.btn_save.setEnabled(True)
    window.word_compare_mode = window._has_word_replacement_candidates()
    window._sync_ui_mode()
    window.render_word_preview()
    window._clear_info_bar_message()
    tips = []
    if method:
        tips.append("📝 已完成 .doc 转换，现已进入 Word 替换工作台。")
    if action == "remove":
        tips.append("🔓 Word 已解除密码，导出时不带密码")
    elif action == "open":
        tips.append("ℹ️ Word 已打开。导出时不带密码（python-docx 不支持加密保存）")
    if window._word_picture_count:
        tips.append(f"含 {window._word_picture_count} 处图片，图中文字不会自动替换，请另行核对。")
    if tips:
        window._set_info_bar_message("  ".join(tips))
    return True


def open_legacy_word(window, fname):
    """v35.1: 转换前显示格式限制与安装提示。"""
    # W10: 探测路径和调用路径相同，含 macOS 和 Linux 别名。
    if shutil.which(resolve_soffice_cmd()):
        method = "libreoffice"
    elif shutil.which("antiword"):
        method = "antiword"
    else:
        _show_doc_install_guide(window)
        return False
    tool_name = "LibreOffice" if method == "libreoffice" else "antiword"
    note = "（antiword 只保留纯文本，会丢失格式）" if method == "antiword" else "转换后可能丢失部分格式。"
    reply = QMessageBox.question(
        window, "格式提示",
        f".doc 是旧版 Word 格式，将使用 {tool_name} 转换。\n{note}\n\n"
        "建议先在 Word 中另存为 .docx 格式以获得最佳效果。\n\n是否继续转换？",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    return reply == QMessageBox.StandardButton.Yes and open_word(window, fname, method=method)


def _show_doc_install_guide(window):
    """显示 .doc 转换工具安装指南（v35.1 新增）"""
    import platform
    system = platform.system()

    if system == 'Darwin':  # macOS
        guide = """
<h3>安装 LibreOffice（推荐）</h3>
<p>在终端执行：</p>
<code style="background:#f5f5f5;padding:8px;display:block;">brew install --cask libreoffice</code>

<h4 style="margin-top:16px;">或使用轻量级方案 antiword</h4>
<p>在终端执行：</p>
<code style="background:#f5f5f5;padding:8px;display:block;">brew install antiword</code>
<p style="color:#666;margin-top:8px;">注：antiword 只能提取纯文本，会丢失格式</p>
"""
    elif system == 'Windows':
        guide = """
<h3>安装 LibreOffice（推荐）</h3>
<p>请从官网下载安装：</p>
<a href="https://www.libreoffice.org/download/download/">https://www.libreoffice.org/download/</a>
<p style="margin-top:8px;">选择 Windows 版本下载并安装</p>

<h4 style="margin-top:16px;">安装后重启本软件即可</h4>
"""
    else:  # Linux
        guide = """
<h3>安装 LibreOffice（推荐）</h3>
<p>根据您的发行版执行：</p>
<code style="background:#f5f5f5;padding:8px;display:block;">
# Debian/Ubuntu
sudo apt install libreoffice

# Fedora
sudo dnf install libreoffice

# Arch Linux
sudo pacman -S libreoffice
</code>

<h4 style="margin-top:16px;">或使用轻量级方案 antiword</h4>
<code style="background:#f5f5f5;padding:8px;display:block;">
# Debian/Ubuntu
sudo apt install antiword

# Fedora
sudo dnf install antiword
</code>
<p style="color:#666;margin-top:8px;">注：antiword 只能提取纯文本，会丢失格式</p>
"""

    msg = QMessageBox(window)
    msg.setWindowTitle("缺少 .doc 转换工具")
    msg.setTextFormat(Qt.TextFormat.RichText)
    msg.setText(guide)
    msg.setIcon(QMessageBox.Icon.Information)
    msg.setStyleSheet("""
        QMessageBox {
            min-width: 450px;
        }
        QLabel {
            min-width: 400px;
        }
    """)
    try:
        msg.exec()
    finally:
        msg.deleteLater()
