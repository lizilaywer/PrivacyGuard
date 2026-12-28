# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""User-initiated, page-scoped OCR. Only stage positions for visual review."""
from PyQt6.QtCore import Qt

from privacyguard.utils.literal_keywords import configured_keywords
from privacyguard.utils.pdf_owner import start_pdf_worker
from privacyguard.utils.review_decisions import page_fingerprint
from privacyguard.utils.scan_state import document_busy
from privacyguard.utils.watermark_proposals import append_proposals
from privacyguard.utils.worker_lifecycle import connect_current_worker


def remember(window, terms=None):
    # Never persist a second copy of a selection in preferences or drafts.
    window._watermark_terms = terms
    window._watermark_hint = ""


def update_button(window, busy):
    button = getattr(window.review_panel, "watermark_button", None)
    if button is None:
        return
    button.setVisible(window.doc is not None)
    button.setEnabled(not busy and window.doc is not None)
    targeted = bool(getattr(window, "_watermark_terms", None))
    button.setText("本页抗水印补查" + (" · 沿用框选词" if targeted else ""))
    scope = "沿用上次框选全文查找的词和替换内容" if targeted else "使用当前文字规则和自定义关键词"
    button.setToolTip(scope + "，只补读当前页的扫描图。不会清除水印，新增位置需核对后才遮罩。")


def show_hint(window, worker):
    pages = getattr(worker, "interference_pages", None)
    if not pages or getattr(window, "doc", None) is None:
        return False
    numbers = "、".join(str(i+1) for i in sorted(pages)[:4]) + ("…" if len(pages) > 4 else "")
    window._watermark_hint = f"第 {numbers} 页可能有底纹干扰，可在「脱敏复核」中做本页抗水印补查。"
    window._set_info_bar_message("扫描完成。" + window._watermark_hint)
    return True


def _toggle(window, worker):
    busy = worker is not None
    window.active_worker = worker
    window.active_task_type = "scan" if busy else None
    window.btn_scan.setEnabled(not busy)
    window.btn_cancel_scan.setVisible(busy)
    window.btn_cancel_scan.setEnabled(True)
    window.progress.setValue(0)
    if hasattr(window, "progress_shell"):
        window.progress_shell.setVisible(busy)
    if not busy:
        window._sync_ui_mode()
    window._refresh_undo_redo_buttons()


def start(window, factory, names):
    if document_busy(window) or window.doc is None or getattr(window, "_closing", False):
        return
    page = window.current_page
    doc, revision = window.doc, window._source_revision
    generation = window._document_generation
    entry = window.page_data.get(page)
    if entry is None or not window._ensure_edit_permission():
        return

    def current():
        return (window.doc is doc and generation == window._document_generation
                and window._source_revision is revision and window.page_data.get(page) is entry)

    if not current() or document_busy(window):
        return
    terms = window._watermark_terms
    rules = [] if terms else [r for r in window.active_rules
                              if r and r not in ("__SEAL_DETECTION__", "__SIGNATURE_DETECTION__")]
    if not terms and not rules and not configured_keywords(window.custom_keywords, window.custom_keyword_rules):
        window._set_info_bar_message("请在设置中选择文字规则、填写自定义关键词，或先框选文字并全文查找。")
        return
    try:
        if revision is not None:
            revision.verify()
        fingerprint = page_fingerprint(doc[page])
        worker = factory(window.file_path, rules, window.use_enhance, "" if terms else window.custom_keywords,
                         window.scan_level, window.offset_x, window.offset_w,
                         custom_keyword_rules=terms or window.custom_keyword_rules,
                         rule_name_pairs=[("全文查找", ".")] if terms else list(names.items()),
                         pdf_open_password=window._pdf_auth_password,
                         pdf_bytes=doc.tobytes() if window._pdf_modified else None,
                         parent=window, deep_page=page)
    except Exception:
        window._set_info_bar_message("无法核对页面或识别设置，未开始补查。")
        return
    result, staged = {}, {}
    connect_current_worker(window, "active_worker", worker, worker.page_result_signal, staged.__setitem__)
    connect_current_worker(window, "active_worker", worker, worker.finished_signal, result.update)
    connect_current_worker(window, "active_worker", worker, worker.progress_signal, window.progress.setValue)

    def commit():
        if revision is not None:
            revision.verify()
        if page_fingerprint(doc[page]) != fingerprint:
            return "页面内容已变化，补查结果已舍弃。"
        meta = result.get("__scan_meta__", {})
        if meta.get("cancelled"):
            return "已取消补查，原有标记不变。"
        if meta.get("failed") or page not in staged or meta.get("completed") != [page] or meta.get("issues"):
            return "本页补查未完成，未采用新位置。请核对原页。"
        used, limited = worker.interference_pages.get(page, (0, False))
        count = append_proposals(entry, staged[page], fingerprint, targeted=bool(terms),
                                 keyword_replacements=getattr(worker, "keyword_replace_map", None))
        if count:
            window._capture_undo_state()
            window.btn_save.setEnabled(True)
            window.show_pending_review()
            message = f"新增或更新 {count} 处待确认，点击查看原文。"
        elif not used:
            message = "未找到可补读的扫描行，请核对原图。"
        else:
            message = "未发现新位置，仍请核对原图。"
        return f"第 {page+1} 页" + ("仅补查了部分区域。" if limited else "补查结束。") + message

    def finish():
        worker.deleteLater()
        if window.active_worker is not worker or getattr(window, "_closing", False):
            return
        _toggle(window, None)
        if not current():
            return
        try:
            message = commit()
        except Exception:
            message = "未能完成补查核对，请查看本页标记。"
        window._watermark_hint = message
        window._set_info_bar_message(message)
        window.refresh_review()

    worker.finished.connect(finish, Qt.ConnectionType.QueuedConnection)
    _toggle(window, worker)
    window._watermark_hint = ""
    window.refresh_review()
    window._set_info_bar_message(f"正在补读第 {page+1} 页，原图和原有标记保持不变…")
    try:
        start_pdf_worker(worker)
    except Exception:
        finish()
