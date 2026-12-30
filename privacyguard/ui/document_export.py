# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""工作台的 PDF/Word 另存操作。界面只负责选择、确认和反馈。"""
import os
from contextlib import contextmanager
from datetime import datetime
from zipfile import BadZipFile

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
from docx.opc.exceptions import PackageNotFoundError

from privacyguard.report import build_redact_report
from privacyguard.session_store import finish_draft
from privacyguard.utils.export_transaction import (
    ExportValidationError, save_report_copy, save_verified_docx,
)
from privacyguard.utils.helpers_pdf import effective_pdf_export_masks
from privacyguard.utils.helpers_ui import open_path_in_system
from privacyguard.utils.pdf_structure import PDF_ENGINE_ERRORS, pdf_export_error_message
from privacyguard.utils.review_decisions import conflict_message, pending_message
from privacyguard.utils.scan_state import direction_message, document_busy

from . import wrap_review


@contextmanager
def _waiting():
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


@contextmanager
def _export_session(window, *, pdf):
    flag = "_pdf_export_running" if pdf else "_word_export_running"
    setattr(window, flag, True)
    try:
        window._refresh_undo_redo_buttons()
        yield
    finally:
        setattr(window, flag, False)
        window._refresh_undo_redo_buttons()
        if pdf and window.review_dock.isVisible():
            window.refresh_review()


def save_document(window):
    """v37.3: 入口不重入。仅接受同一份原件、同一工作版本的保存请求。"""
    if getattr(window, "_pdf_export_running", False) or getattr(window, "_word_export_running", False):
        return
    pdf = window.doc is not None
    if not pdf and not window.word_doc:
        return
    revision = window._source_revision
    generation = getattr(window, "_document_generation", None)
    if pdf:
        fname, selected = QFileDialog.getSaveFileName(
            window, "保存 PDF", getattr(window, "_image_export_suggestion", ""),
            "PDF Files (*.pdf);;PDF 更多导出方式 (*.pdf)")
    else:
        fname, selected = QFileDialog.getSaveFileName(window, "保存 Word", "", "Word 文档 (*.docx)")
    if not fname or revision is None or window._source_revision is not revision:
        return
    if document_busy(window):
        QMessageBox.information(window, "请等待识别" if pdf else "正在处理", "请先完成或停止识别，再导出当前文档。")
        return
    if pdf and not window._ensure_edit_permission():  # cp114
        return
    if (revision is not window._source_revision or document_busy(window)
            or generation != getattr(window, "_document_generation", None)):
        return
    with _export_session(window, pdf=pdf):
        if pdf:
            _save_pdf(window, fname, selected, revision)
        elif _confirm_word_scan(window) and revision is window._source_revision:
            window._save_word(fname)


def _confirm_pdf_scope(window, masks):
    """O1: 未扫描页、跨行候选、方向和替换冲突合并为一次提醒。"""
    pages = window.page_data
    scanned = len(getattr(window, "_ocr_processed_pages", None) or ())
    targeted = getattr(window, "_targeted_incomplete", False)
    warning = ""
    if scanned < len(pages) or targeted:
        warning = wrap_review.coverage(pages, scanned, targeted) + "请核对其他敏感信息。"
    candidates = pending_message(pages)
    direction = direction_message(pages, warn_only=True)
    pending = "\n\n".join(filter(None, (candidates, conflict_message(masks), direction)))
    if warning or pending:
        title = "请核对导出范围" if warning or direction else ("有候选尚未确认" if candidates else "替换规则有重叠")
        reply = QMessageBox.warning(
            window, title, "\n\n".join(filter(None, (warning, pending, "确定仍要保存吗？"))),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return None
    return warning, pending


def _save_pdf(window, fname, selected, revision):
    from privacyguard.utils.pdf_export import PdfExportPlan
    from .dialogs.pdf_export_options_dialog import choose_pdf_export_policy, confirm_output_permissions

    if not confirm_output_permissions(window) or revision is not window._source_revision:
        return
    title = "无法完成导出清点"
    try:
        revision.verify()
        masks = effective_pdf_export_masks(window.page_data)
        policy, hidden = choose_pdf_export_policy(window, window.doc, selected, masks=masks)
        if policy is None or revision is not window._source_revision:
            return
        notes = _confirm_pdf_scope(window, masks)
        if notes is None or revision is not window._source_revision:
            return
        title = "导出失败"
        plan = PdfExportPlan.capture(window, masks, policy)
        warned_pages = []
        details = _write_pdf(window, fname, plan, warned_pages)
    except (OSError, ValueError, KeyError, *PDF_ENGINE_ERRORS) as exc:
        QMessageBox.critical(window, title, pdf_export_error_message(exc))
        return
    if details is None:
        window._set_info_bar_message("已返回复核，未保存本次结果。")
        return
    # cp88: 仅在校验并发布成功后结束该文档的草稿。
    draft_note = finish_draft(window)
    _pdf_receipt(window, fname, plan, hidden, notes, warned_pages, details, draft_note)


def _write_pdf(window, fname, plan, warned_pages):
    from .dialogs.pdf_export_progress import PdfExportProgress
    from .dialogs.pdf_export_options_dialog import confirm_pdf_text_warnings

    progress = PdfExportProgress(window)

    def confirm(pages):
        progress.hide()
        return confirm_pdf_text_warnings(window, pages, warned_pages)

    try:
        with _waiting():
            return plan.write(fname, progress=progress.advance, confirm_warnings=confirm)
    finally:
        progress.hide()
        progress.deleteLater()


def _pdf_receipt(window, fname, plan, hidden, notes, warned_pages, details, draft_note):
    warning, pending = notes
    encrypted = bool(plan.protections)
    enc_note = f"\n\n✅ 已加密（已验证{plan.protections}）" if encrypted else ""
    title = "已保存"
    if warning:
        body = f"文件已保存至：\n{fname}{enc_note}\n\n{warning}"
    elif warned_pages or pending:
        body = f"已按你的选择保存至：\n{fname}{enc_note}"
    else:
        body = f"文件已保存，并完成导出复查：\n{fname}{enc_note}"
        title = "成功"
    if warned_pages:
        body += f"\n\n有 {len(warned_pages)} 页的遮罩或文字需要复核。"
    if pending:
        body += "\n\n" + pending
    if draft_note:
        body += "\n\n" + draft_note
        title = "已保存，请核对本机草稿"
    # cp87: 本机位置只在成功提示显示，不写入分享用的脱敏报告。
    report = build_redact_report(None, len(window.page_data), plan.masks, None, encrypted=encrypted,
                                 now_str=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    report = "\n\n".join(filter(None, (report, hidden, details if warned_pages else "", pending, warning)))
    _success(window, fname, title, body, report)


def _success(window, fname, title, body, report=None):
    box = QMessageBox(window)
    try:
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(body + ("\n\n点“显示详细信息”可查看脱敏报告。" if report else ""))
        save = None
        if report:
            from privacyguard.ui.office_style import set_report_details
            set_report_details(box, report)
            save = box.addButton("导出报告", QMessageBox.ButtonRole.ActionRole)
        open_doc = box.addButton("打开文档", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        clicked = box.clickedButton()
        if save is not None and clicked is save:
            try:
                report_path = save_report_copy(fname, report)
                window._set_info_bar_message(f"📄 脱敏报告已导出：{os.path.basename(report_path)}")
            except OSError as exc:
                QMessageBox.critical(window, "报告导出失败", str(exc))
        elif clicked is open_doc:
            ok, error = open_path_in_system(fname)
            if not ok:
                QMessageBox.warning(window, "打开失败", f"无法打开导出的文档：\n{error}")
    finally:
        box.deleteLater()


def _confirm_word_scan(window):
    """W8: 未完成的扫描仍可由用户确认保存。"""
    meta = getattr(window, "_word_scan_meta", None)
    if meta is not None and not meta.get("was_cancelled"):
        return True
    summary = ("当前文档尚未执行过智能扫描。" if meta is None else
               f"智能扫描未完成，已检查 {meta.get('scanned_blocks', 0)}/{meta.get('total_blocks', 0)} 个块。")
    reply = QMessageBox.question(
        window, "扫描不完整", summary + "\n\n未扫描的内容可能含有敏感信息，保存后不会对其做智能脱敏。\n\n是否仍要继续保存？",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
    )
    return reply == QMessageBox.StandardButton.Yes


def save_word(window, fname):
    """校验原件并使用工作副本。确认覆盖范围时保留原来的鼠标样式。"""
    from docx import Document
    from privacyguard.utils.word_parts import apply_word_data
    from .dialogs.word_coverage_dialog import confirm_word_coverage

    try:
        revision = window._source_revision
        with _waiting():
            revision.verify()
            doc = Document(window.file_path)
            revision.verify()
            notes = apply_word_data(doc, window.word_data, window.word_replace_rules,
                                    window.replacement_text, window.custom_keyword_rules)
        if not confirm_word_coverage(window, notes) or window._source_revision is not revision:
            return
        with _waiting():
            save_verified_docx(doc, fname, [window.file_path, window._word_input_source_path],
                               source_revision=revision)
    except ExportValidationError as exc:
        QMessageBox.critical(window, "保存失败", str(exc))
    except PermissionError:
        QMessageBox.critical(
            window, "保存失败", f"没有写入权限：\n{fname}\n\n建议：\n1. 检查文件是否被其他程序打开\n2. 检查文件夹权限\n3. 尝试保存到其他位置"
        )
    except (OSError, RuntimeError, ValueError, KeyError, AttributeError, PackageNotFoundError, BadZipFile) as exc:
        # W7: 损坏模板只报告类型，不复制原文或底层异常路径。
        QMessageBox.critical(
            window, "保存失败", f"保存 Word 文档时出错：\n{type(exc).__name__}\n\n"
            "请尝试：\n1. 重启应用\n2. 在 Word 中手动打开文件\n3. 导出错误日志以供分析"
        )
    else:
        _success(window, fname, "成功", f"文件已保存至：\n{fname}")
