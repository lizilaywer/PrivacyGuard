# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""One restorable PDF revision including page masks, coverage and bookmark targets."""
from __future__ import annotations

import copy
import hashlib
import math
from pathlib import Path

import fitz

from .helpers_pdf import restore_page_data
from .helpers_bookmark import redact_toc_titles


def history_snapshots(window):
    """按引用迭代存活快照。被栈淘汰的初始版本仍用于重置。"""
    baseline = getattr(window, "_undo_baseline", None)
    if baseline is not None:
        yield baseline
    yield from window._undo_stack
    yield from window._redo_stack


def reset_history(window, baseline=None):
    """cp83: 关闭或重置时统一撤销栈、重做栈和独立基线。"""
    window._undo_baseline = baseline
    window._undo_stack = [] if baseline is None else [baseline]
    window._redo_stack = []
    window._refresh_undo_redo_buttons()
    window._sweep_undo_spill_files()  # v40.1.4（F2）：清理已失去引用的落盘快照


def bookmark_state(window, *, disk=False):
    """Keep the actual approved titles. Never persist temporary search strings."""
    edited = bool(getattr(window, "toc_edited", False))
    applied = bool(getattr(window, "_bookmark_redact_applied", False))
    if not edited and not applied:
        return None
    panel = getattr(window, "bookmark_panel", None)
    if panel is None:
        return None
    toc = getattr(window, "_toc_effective", None)
    if toc is None:
        toc = panel.collect_toc()
    if not isinstance(toc, list):
        return None
    entries = copy.deepcopy(toc)
    state = {"toc": entries, "edited": edited, "applied": applied}
    if disk:
        # Avoid duplicating unchanged titles from the input document on disk.
        original = getattr(window, "_toc_original", [])
        for i, row in enumerate(entries):
            if i < len(original) and row[1] == original[i][1]:
                row[1] = None
    else:
        state["targeted"] = copy.deepcopy(getattr(window, "_targeted_toc_rules", None))
    return state


def _validated_bookmarks(state, doc, *, disk):
    if state is None:
        return None
    if not isinstance(state, dict) or not isinstance(state.get("toc"), list):
        raise ValueError("书签快照无效")
    source = doc.get_toc() if disk else []
    entries = []
    depth = 0
    for i, row in enumerate(state["toc"]):
        level, title, page = row
        if title is None and i < len(source):
            title = source[i][1]
        if (not isinstance(title, str) or type(level) is not int or type(page) is not int
                or not 1 <= level <= depth + 1 or not -1 <= page <= len(doc)):
            raise ValueError("书签位置无效")
        entries.append([level, title, page])
        depth = level
    return dict(toc=entries, applied=bool(state.get("applied")),
                edited=bool(state.get("edited") or disk),
                targeted=None if disk else copy.deepcopy(state.get("targeted")))


def restore_bookmarks(window, state):
    window._targeted_toc_rules = None
    window._bookmark_redact_applied = False
    window.toc_edited = None
    if hasattr(window, "_load_pdf_toc"):
        window._load_pdf_toc()
    if not state:
        return
    window._targeted_toc_rules = state["targeted"]
    window._bookmark_redact_applied = state["applied"]
    window.toc_edited = state["edited"]
    window._toc_effective = state["toc"]
    window.bookmark_panel.load_toc(state["toc"])


def _shift(toc, insert_at, count, deleted):
    """0-based page operations, 1-based destinations. Deleted destinations stay disabled."""
    result = []
    for level, title, page in toc:
        index = page - 1
        if index in deleted:
            page = -1
        elif index >= 0:
            page -= sum(1 for removed in deleted if removed < index)
            if insert_at is not None and index >= insert_at:
                page += count
        result.append([level, title, page])
    return result


def remap_bookmarks(window, *, document, insert_at=None, count=0, deleted=()):
    """Rebase both the original and edited panel against one structural operation."""
    if not getattr(window, "_toc_loaded", False):
        return
    source = getattr(window, "_toc_original", [])
    visible = (window.bookmark_panel.collect_toc() if getattr(window, "toc_edited", False)
               else getattr(window, "_toc_effective", source))
    original = _shift(source, insert_at, count, deleted)
    current = _shift(visible, insert_at, count, deleted)
    # A page rebuilt by cropping has a new xref even when its number is unchanged.
    edited = getattr(window, "toc_edited", False)
    actual = document.get_toc(simple=True)
    if actual != original:
        if len(actual) == len(original) and all(x[:2] == y[:2] for x, y in zip(actual, original)):
            for i, (now, desired) in enumerate(zip(actual, original)):
                if now[2] != desired[2] and desired[2] > 0:
                    document.set_toc_item(i, kind=fitz.LINK_GOTO, pno=desired[2])
        else:
            edited = True
    return original, current, edited


def export_bookmarks(window, document):
    """cp_bookmark: 在任何进度回调前固定已核对的书签，避免重复替换。"""
    if getattr(window, "toc_edited", False):
        current = window.bookmark_panel.collect_toc()
    elif getattr(window, "_bookmark_redact_applied", False):
        current = getattr(window, "_toc_effective", None)
    else:
        current = None
    if current is None and getattr(window, "bookmark_redact_enabled", False):
        current = redact_toc_titles(document.get_toc(simple=True), window._collect_active_toc_rules())
    return copy.deepcopy(current)


def apply_bookmarks(destination, approved):
    """None 保留原书签，空列表表示明确删除全部书签。"""
    if approved is not None and approved != destination.get_toc(simple=True):
        destination.set_toc(approved)


def write_bookmarks(window, destination):
    apply_bookmarks(destination, export_bookmarks(window, destination))


def validate_restore(window, snap, *, disk=False, data=None):
    """Prepare the entire replacement before the old document or history is touched."""
    if not isinstance(snap, dict):
        raise ValueError("没有快照")
    if disk:
        if snap.get("pdf_modified") and not data:
            raise ValueError("缺少页面快照")
    else:
        data = snap.get("pdf_bytes")
        if data is None and snap.get("pdf_spill_path"):
            path = snap["pdf_spill_path"]
            if path not in getattr(window, "_undo_spill_files", ()):
                raise ValueError("快照路径失效")
            data = Path(path).read_bytes()
            if hashlib.sha256(data).hexdigest() != snap.get("spill_digest"):
                raise ValueError("快照不完整")
        if not data:
            raise ValueError("缺少页面快照")
    candidate = fitz.open(stream=data, filetype="pdf") if data else window.doc
    try:
        if data:
            required = bool(candidate.needs_pass)
            expected = getattr(window, "_source_had_password", None)
            if expected is not None and required != expected:
                raise ValueError("快照与原文的打开密码状态不一致")
            password = getattr(window, "_pdf_auth_password", "")
            if required or (password and not candidate.permissions & fitz.PDF_PERM_MODIFY):
                if not password or not candidate.authenticate(password):
                    raise ValueError("快照未解锁")
        if data and candidate.is_repaired:
            raise ValueError("快照需要修复")
        total = len(candidate)
        if total == 0 or total != snap.get("page_count", total):
            raise ValueError("页面数量不符")
        pages = restore_page_data(snap["page_data"])
        if disk and set(pages) != set(range(total)):
            raise ValueError("页码不连续")
        if any(type(n) is not int or n < 0 or n >= total for n in pages):
            raise ValueError("遮罩页码无效")
        page = int(snap.get("current_page", 0))
        if not 0 <= page < total:
            raise ValueError("当前页码无效")
        coverage = set(snap.get("processed_pages", ()))
        if not coverage.issubset(set(range(total))):
            raise ValueError("扫描页码无效")
        bookmarks = _validated_bookmarks(snap.get("bookmarks"), candidate, disk=disk)
        return candidate, pages, page, coverage, bookmarks
    except Exception:
        if candidate is not window.doc:
            candidate.close()
        raise


def draft_mask_count(draft):
    if not isinstance(draft.get("page_data"), dict) or not math.isfinite(float(draft.get("saved_at", 0))):
        raise ValueError("无效的草稿")
    from .pdf_hits import hit_groups
    active = pending = 0
    for entry in draft["page_data"].values():
        for k in ("ocr", "manual", "_pending"):
            hits = [t[5] if len(t) >= 6 else {} for t in entry.get(k, [])]
            if k == "_pending":
                pending += len(hit_groups(hits))
            else:
                active += len(hit_groups(hits))
    return active, pending
