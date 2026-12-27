# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Confirm only the visible two-part keywords of the current PDF operation."""

from copy import deepcopy
from PyQt6.QtWidgets import QDialog, QMessageBox

from privacyguard.utils.export_transaction import ExportValidationError
from privacyguard.utils.literal_keywords import KEYWORD_RULE
from privacyguard.utils.pdf_hits import effective_entry, hit_groups, value
from privacyguard.utils.review_decisions import (
    decide_pdf_group, page_fingerprint, pdf_review_rows, pending_count, scan_notice,
)
from privacyguard.utils.scan_state import document_busy
from .dialogs.wrap_review_dialog import WrapReviewDialog
from .review_preview import review_preview


def coverage(data, processed, incomplete=False):
    """A file-wide keyword lookup does not imply full preset coverage."""
    if processed:
        message = f"智能扫描已覆盖 {processed}/{len(data)} 页。"
    else:
        targeted = any(value(h, "rule") == "全文查找" for entry in data.values()
                       for k in ("manual", "_pending") for h in entry.get(k, []))
        message = ("已按指定文字查找。" if targeted and not incomplete else "") + "尚未执行完整的智能扫描。"
    return message + ("全文查找未完成。" if incomplete else "")


def count_applied(data):
    return sum(len(hit_groups(layer)) for entry in data.values()
               for layer in effective_entry(entry).values())


def remember_batch(window, page, hits):
    """A new targeted scan may share a page with unrelated, older proposals."""
    worker = getattr(window, "active_worker", None)
    if worker is None:
        return
    batch = getattr(worker, "_wrap_batch", None)
    fresh = [hit for hit in hits if value(hit, "status") == "suggested"]
    if fresh or batch is not None:
        if batch is None:
            worker._wrap_batch = batch = {}
        batch[page] = fresh


def preview_rows(data, batch=None):
    """One or two explicit complete keywords with the same source and replacement."""
    rows = []
    chosen = None
    for page in sorted(batch if batch is not None else data):
        pending = data.get(page, {}).get("_pending", [])
        if not pending:
            continue
        allowed = {id(h) for h in batch[page]} if batch is not None else None
        for group in hit_groups(pending):
            if len(group) != 2 or not all(isinstance(h, dict) for h in group):
                continue
            first = group[0]
            action = first.get("action")
            rule = {"targeted": "全文查找", "scan": KEYWORD_RULE}.get(action)
            if not rule or not first.get("rule_id") or not first.get("group"):
                continue
            if any(h.get("rule") != rule or h.get("rule_id") != first["rule_id"]
                   or h.get("status") != "suggested" or h.get("conflict")
                   or h.get("action") != action or h.get("part") != i
                   or (allowed is not None and id(h) not in allowed)
                   for i, h in enumerate(group)):
                continue
            key = (action, first["rule_id"], tuple(h["replace_text"] for h in group if h.get("replace_text")))
            if chosen is not None and chosen != key:
                continue
            chosen = key
            rows.append(next(pdf_review_rows(page, {"_pending": group})))
            if len(rows) == 2:
                return rows
    return rows


def defer_scan_prompt(window):
    """Replace the normal completion dialog only after an eligible, successful scan."""
    worker = getattr(window, "active_worker", None)
    batch = getattr(worker, "_wrap_batch", None)
    if not batch or getattr(window, "_pending_error_msg", None):
        return False
    worker._wrap_rows = preview_rows(window.page_data, batch)
    return bool(worker._wrap_rows)


def status_text(data):
    count = pending_count(data)
    status = f"已遮住 {count_applied(data)} 处"
    return status + (f"，另有 {count} 处待确认，尚未遮罩。" if count else "。")


def _verify_source(window):
    revision = getattr(window, "_source_revision", None)
    if revision is not None:
        revision.verify()


def _commit(window, rows, originals, fingerprints):
    """Stage all decisions first. Preserve live canvas lists and create one undo step."""
    staged = {}
    for page, original in originals.items():
        if window.page_data.get(page) != original or page_fingerprint(window.doc[page]) != fingerprints[page]:
            return False
        staged[page] = deepcopy(original)
    for row in rows:
        page = row["page"]
        if not decide_pdf_group(staged[page], row, "confirmed", fingerprints[page]):
            return False
    for page, entry in staged.items():
        live = window.page_data[page]
        for key in ("manual", "ocr", "_review", "_pending"):
            live.setdefault(key, [])[:] = entry.get(key, [])
    window._capture_undo_state()
    window.btn_save.setEnabled(True)
    window.render_view()
    window.refresh_review()
    return True


def offer(window, rows=None):
    """Preview after a completed worker, an exact restore or a user request."""
    if window.doc is None or document_busy(window) or getattr(window, "_closing", False):
        return
    if rows is None:
        rows = preview_rows(window.page_data)
    if not rows:
        return
    doc = window.doc
    generation = window._document_generation
    try:
        _verify_source(window)
        pages = {r["page"] for r in rows}
        originals = {p: deepcopy(window.page_data[p]) for p in pages}
        fingerprints = {p: page_fingerprint(doc[p]) for p in pages}
        from privacyguard.utils.scan_state import direction_message
        previews = [(r["page"] + 1, review_preview(doc[r["page"]], r["parts"], 218,
                                                   require_all=True, turn=r.get("reading_turn", 0))) for r in rows]
        dialog = WrapReviewDialog(
            window, previews, count_applied(window.page_data),
            remaining=pending_count(window.page_data) - len(rows),
            notice="\n".join(filter(None, (scan_notice(window.page_data, include_pending=False),
                                            direction_message(window.page_data)))))
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
        if (window.doc is not doc or window._document_generation != generation
                or document_busy(window) or getattr(window, "_closing", False)):
            return
        if accepted:
            _verify_source(window)
            if not _commit(window, rows, originals, fingerprints):
                QMessageBox.warning(window, "请重新复核", "标记或页面已变化，未应用本次确认。")
        if pending_count(window.page_data):
            window.show_pending_review()
        window._set_info_bar_message(status_text(window.page_data))
    except (RuntimeError, ValueError, KeyError, IndexError, TypeError, OSError, ExportValidationError):
        QMessageBox.warning(window, "请逐条复核", "无法核对全部跨行位置，请检查原件和「脱敏复核」中的待确认项。")
        window.show_pending_review()
