# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Document-scoped jobs and results. A delivered 'finished' is not proof of coverage."""
from dataclasses import dataclass, field


def document_busy(window):
    # Includes the interval after run() returns but before queued results arrive.
    return (any(getattr(window, name, None) is not None
                for name in ("active_worker", "_search_worker", "_region_ocr_worker"))
            or bool(getattr(window, "_pdf_export_running", False))
            or bool(getattr(window, "_watermark_running", False))
            or bool(getattr(window, "_word_export_running", False)))


def word_snapshot(previous, results):
    """Never drop saved manual marks or whole blocks on a failed worker copy."""
    output = dict(results or {})
    meta = output.pop("__scan_meta__", None)
    if (not isinstance(meta, dict) or output.keys() != previous.keys()
            or any(not isinstance(entry, dict)
                   or any(entry.get(field) != previous[key].get(field)
                          for field in ("text", "_positions", "_soft_breaks", "manual"))
                   for key, entry in output.items())):
        return previous, {"processed_items": 0, "total_items": len(previous),
                          "error_type": (meta or {}).get("error_type") if isinstance(meta, dict)
                          and meta.get("error_type") else "SnapshotMismatch"}
    return output, meta


def advance_generation(window):
    window._document_generation = getattr(window, "_document_generation", 0) + 1


@dataclass
class ScanProgress:
    """Owned by one worker. Only copies of counts and non-sensitive reasons cross Qt."""
    total: int = 0
    completed: set = field(default_factory=set)
    issues: dict = field(default_factory=dict)
    directions: dict = field(default_factory=dict)

    def direction(self, page, frame, *, whole=False):
        """Report display-relative angles only. Never send images or text across Qt."""
        if not frame.turn and not frame.uncertain:
            return
        info = self.directions.setdefault(page, {"turn": 0, "review": False, "whole": False})
        if frame.uncertain:
            info["review"] = True
            if whole and not info["turn"]:
                info["turn"] = frame.turn
                info["whole"] = True
        elif not info["turn"] or info["turn"] == frame.turn:
            info["turn"] = frame.turn
            info["whole"] = whole
        else:
            info["whole"] = False
            info["review"] = True

    def issue(self, page, reason):
        reasons = self.issues.setdefault(page, [])
        if reason not in reasons:
            reasons.append(reason)
        self.completed.discard(page)

    def finish(self, cancelled, failed):
        return {"__scan_meta__": {
            "total": self.total, "completed": sorted(self.completed),
            "issues": {p: list(v) for p, v in self.issues.items()},
            **({"directions": self.directions.copy()} if self.directions else {}),
            "cancelled": bool(cancelled), "failed": bool(failed),
        }}


def cancelled(window, result):
    meta = (result or {}).get("__scan_meta__")
    if meta is not None:
        return bool(meta.get("cancelled"))
    legacy_worker = getattr(window, "active_worker", None)
    return bool(legacy_worker and legacy_worker.isInterruptionRequested())


def incomplete_message(result):
    meta = (result or {}).get("__scan_meta__") or {}
    issues = meta.get("issues", {})
    total = meta.get("total", 0)
    covered = len(meta.get("completed", ()))
    if not issues and covered >= total and not meta.get("failed"):
        return ""
    lines = [f"完整检查了 {covered}/{total} 页。已找到的遮罩已保留。"]
    for i in sorted(issues)[:6]:
        lines.append(f"第 {i+1} 页 · " + "、".join(issues[i]))
    if len(issues) > 6:
        lines.append(f"另有 {len(issues)-6} 页未完成检查。")
    lines.append("请复核未完成的页面，可重新扫描或手动框选。")
    return "\n".join(lines)


def accept_pdf_result(window, result, targeted=False):
    """Keep full-scan coverage distinct from an ad hoc lookup."""
    meta = (result or {}).get("__scan_meta__", {})
    directions = meta.get("directions", {})
    for number in set(meta.get("completed", ())) | set(directions):
        entry = getattr(window, "page_data", {}).get(number)
        if not isinstance(entry, dict):
            continue
        if number in directions:
            entry["_direction"] = dict(directions[number])
        elif not targeted:
            entry.pop("_direction", None)
    if not targeted and "completed" in meta:
        window._ocr_processed_pages.intersection_update(meta["completed"])
    message = incomplete_message(result)
    if targeted:
        window._targeted_incomplete = bool(message or cancelled(window, result))
    return message


def direction_pages(data):
    """Only known quarter turns with explicit flags can reach the preview."""
    entries = {}
    for index, entry in (data or {}).items():
        info = entry.get("_direction") if isinstance(entry, dict) else None
        if (isinstance(info, dict) and type(info.get("turn")) is int
                and info["turn"] in (0, 90, 180, 270)
                and type(info.get("review")) is bool and type(info.get("whole")) is bool
                and (info["turn"] or info["review"])):
            entries[index] = {key: info[key] for key in ("turn", "review", "whole")}
    return entries


def direction_message(data, *, warn_only=False):
    pages = direction_pages(data)
    uncertain = [str(i+1) for i in sorted(pages) if pages[i]["review"]]
    corrected = len(pages)-len(uncertain)
    lines = []
    if corrected and not warn_only:
        lines.append(f"已自动转正识别 {corrected} 页，原页方向未改变。")
    if uncertain:
        where = "、".join(uncertain[:6]) + (" 等" if len(uncertain) > 6 else "")
        lines.append(f"第 {where} 页的文字方向需要核对，可能有遗漏或错位。")
    if lines:
        lines.append("可在「脱敏复核」中查看方向。")
    return "".join(lines)


def sync_bookmarks(window, targeted=False):
    """Only apply bookmark changes when the requested scan actually completed."""
    if not getattr(window, "bookmark_redact_enabled", False) or window.doc is None:
        return
    if targeted:
        terms, replacement = window._targeted_bookmark_request
        window.apply_targeted_terms_to_bookmarks(terms, replacement)
    else:
        window._bookmark_redact_applied = True
        window.refresh_bookmark_preview()
    window._enable_export_for_bookmark_redaction()
