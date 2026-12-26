# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Position-scoped review decisions; no global allowlist or original text."""
import hashlib
import json
import os
import math
from pathlib import Path

def geometry(hit):
    rect = hit.get("rect") if isinstance(hit, dict) else hit
    return [round(value, 4) for value in (rect.x(), rect.y(), rect.width(), rect.height())]


def page_fingerprint(page):
    scale = min(.25, math.sqrt(2000000 / max(1, page.rect.width * page.rect.height)))
    pix = page.get_pixmap(matrix=__import__("fitz").Matrix(scale, scale), annots=False)
    digest = hashlib.sha256(str((tuple(page.rect), tuple(page.cropbox), page.rotation)).encode())
    digest.update(pix.samples)
    for xref in page.get_contents():
        digest.update(page.parent.xref_stream(xref))
    # Visible pixels alone cannot bind invisible OCR text or full-resolution
    # image changes. Hash both text geometry and original image-block bytes.
    digest.update(json.dumps(page.get_text("rawdict", flags=0), sort_keys=True, ensure_ascii=True).encode())
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") == 1:
            digest.update(block.get("image") or b"")
            digest.update(block.get("mask") or b"")
    for widget in page.widgets():
        digest.update(repr((widget.field_name, widget.field_value, tuple(widget.rect))).encode("utf-8"))
    return digest.hexdigest()


def _identity(hit):
    from .pdf_hits import value
    return (value(hit, "rule"), value(hit, "replace_text"), value(hit, "rule_id"))


def pdf_review_hits(entry, hits, fingerprint, *, targeted=False):
    """Only reuse a decision for the same revision, parts, rule and label."""
    from .pdf_hits import hit_groups, value
    by_pos = {tuple(d["geometry"]): d for d in entry.get("_review", [])}
    for decision in by_pos.values():
        if not targeted and decision.get("action") != "targeted":
            decision["stale"] = True
    result = []
    for group in hit_groups(hits):
        hit = group[0]
        decision = by_pos.get(tuple(geometry(hit)))
        if decision and bool(decision.get("action") == "targeted") == targeted:
            parts = [geometry(item) for item in group]
            label = next((value(h, "replace_text") for h in group if value(h, "replace_text")), "")
            same = (decision.get("fingerprint") == fingerprint
                    and decision.get("parts", [decision["geometry"]]) == parts
                    and _identity(decision) == (value(hit, "rule"), label, value(hit, "rule_id")))
            decision["stale"] = not same
            if same and decision["state"] == "excluded":
                continue
            if same and decision["state"] == "confirmed" and value(hit, "status") == "suggested":
                group = [dict(item, status="confirmed") for item in group]
        result.extend(group)
    return result


def apply_scan_groups(entry, hits, page=None, *, targeted=False, incomplete=False):
    """Keep proposals out of canvas masks and of the export path."""
    from .pdf_hits import add_targeted, group_key, value
    if entry.get("_review"):
        hits = pdf_review_hits(entry, hits, page_fingerprint(page), targeted=targeted)
    pending = [h for h in hits if value(h, "status") == "suggested"]
    active = [h for h in hits if value(h, "status") != "suggested"]
    incoming = {group_key(h) for h in hits if group_key(h)}
    old = entry.get("_pending", [])
    keep = [h for h in old if group_key(h) not in incoming
            and (targeted or incomplete or value(h, "action") == "targeted")]
    if old or pending:
        entry["_pending"] = keep + pending
    if targeted:
        return add_targeted(entry, active)
    entry["ocr"][:] = active
    return len(active)


def pending_message(data):
    from .pdf_hits import hit_groups
    count = sum(len(hit_groups(entry["_pending"])) for entry in (data or {}).values()
                if isinstance(entry, dict) and entry.get("_pending"))
    if not count:
        return ""
    return f"还有 {count} 处跨行候选尚未遮罩。请在「脱敏复核」中点击查看，确认后才会遮罩。"


def scan_notice(data):
    """Distinguish proposed masks from masks already applied with a warning."""
    from .pdf_hits import value
    pending = pending_message(data)
    warnings = 0
    for entry in (data or {}).values():
        for key in ("ocr", "manual"):
            warnings += sum(1 for h in entry.get(key, []) if
                            value(h, "review_hint").startswith("图片框"))
    if warnings:
        warning = f"有 {warnings} 处图片定位已遮罩，请点击复核框边是否完整。"
        return "\n".join(filter(None, (pending, warning)))
    return pending


def decide_pdf_group(entry, row, state, fingerprint):
    """A restore or an exclusion applies to every part, never just the first line."""
    from PyQt6.QtCore import QRectF
    from .pdf_hits import grouped_parts, hit_groups, value
    decisions = entry.setdefault("_review", [])
    prior = next((d for d in decisions if d.get("geometry") == row["geometry"]), None)
    if state == "restore":
        if (not prior or prior.get("stale") or prior["state"] != "excluded"
                or prior["fingerprint"] != fingerprint):
            return False
        boxes = [QRectF(*b) for b in prior.get("parts", [prior["geometry"]])]
        label = prior.get("replace_text", "")
        params = {k: prior[k] for k in ("rule", "rule_id", "action", "review_hint") if prior.get(k)}
        if len(boxes) > 1:
            restored = grouped_parts(boxes, label, prior.get("group"), status="confirmed", **params)
            entry["manual" if prior.get("action") == "targeted" else "ocr"].extend(restored)
            prior["state"] = "confirmed"
            return True
        else:
            entry["ocr"].append(dict(params, rect=boxes[0], replace_text=label))
        decisions.remove(prior)
        return True
    hits = entry.get(row["source"], [])
    group = next((g for g in hit_groups(hits) if geometry(g[0]) == row["geometry"]
                  and (not row.get("group") or value(g[0], "group") == row["group"])), None)
    if not group:
        return False
    hit = group[0]
    if row.get("parts") and row["parts"] != [geometry(h) for h in group]:
        return False
    if prior:
        decisions.remove(prior)
    record = {"geometry": geometry(hit), "parts": [geometry(h) for h in group],
              "state": state, "fingerprint": fingerprint,
              "action": value(hit, "action"), "review_hint": value(hit, "review_hint"),
              "replace_text": next((value(h, "replace_text") for h in group if value(h, "replace_text")), ""),
              "rule": value(hit, "rule"), "rule_id": value(hit, "rule_id"), "group": value(hit, "group")}
    decisions.append(record)
    if state == "excluded" or row["source"] == "_pending":
        selected = {id(h) for h in group}
        hits[:] = [h for h in hits if id(h) not in selected]
    if row["source"] == "_pending" and state == "confirmed":
        destination = "manual" if value(hit, "action") == "targeted" else "ocr"
        active = entry[destination]
        active[:] = [h for h in active if not value(hit, "group") or value(h, "group") != value(hit, "group")]
        active.extend(dict(h, status="confirmed") for h in group)
    return True


def pdf_review_rows(page, entry):
    from .pdf_hits import hit_groups, value
    decisions = {tuple(d["geometry"]): d for d in entry.get("_review", []) if not d.get("stale")}
    for source in ("ocr", "manual", "_pending"):
        for index, group in enumerate(hit_groups(entry.get(source, []))):
            hit = group[0]
            position = geometry(hit)
            decision = decisions.get(tuple(position), {}) if source == "ocr" else {}
            label = value(hit, "rule") or ("手工标记" if source == "manual" else "自动识别")
            if len(group) > 1:
                label += f" · {len(group)} 段"
            if source == "_pending":
                label = ("跨行待确认 · " if len(group) > 1 else "关联待确认 · ") + label
            if value(hit, "conflict"):
                label += " · 多条替换规则"
            hint = value(hit, "review_hint")
            if hint and not (source == "_pending" and hint == "跨行"):
                label += " · " + hint
            yield {"page": page, "source": source, "index": index, "geometry": position,
                   "parts": [geometry(h) for h in group], "group": value(hit, "group"),
                   "reason": hint or label, "check_bounds": hint.startswith("图片框"),
                   "label": f"第 {page+1} 页 · " + label,
                   "state": "confirmed" if source == "manual" else decision.get("state", "pending")}
    for d in entry.get("_review", []):
        if d.get("state") == "excluded":
            stale = d.get("stale", False)
            yield {"page": page, "source": "status" if stale else "ocr", "geometry": d["geometry"],
                   "parts": d.get("parts", [d["geometry"]]), "state": "stale" if stale else "excluded",
                   "label": f"第 {page+1} 页 · " + ("原排除已失效，请重新复核" if stale else "已排除位置")}


def valid_pdf_decisions(items):
    if not isinstance(items, list):
        return []
    result = []
    for value in items[:100000]:
        if not isinstance(value, dict) or value.get("state") not in ("confirmed", "excluded"):
            continue
        bounds = value.get("geometry")
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 4 or not all(
            isinstance(n, (int, float)) and math.isfinite(n) for n in bounds):
            continue
        if bounds[2] <= 0 or bounds[3] <= 0 or not isinstance(value.get("fingerprint"), str):
            continue
        parts = value.get("parts", [bounds])
        if (not isinstance(parts, list) or not parts or len(parts) > 1024
                or any(not isinstance(b, (list, tuple)) or len(b) != 4 or not all(
                    type(x) in (int, float) and math.isfinite(x) for x in b) or b[2] <= 0 or b[3] <= 0
                    for b in parts)):
            continue
        result.append(dict(value, geometry=list(bounds)))
    return result


def word_match_key(match):
    data = tuple(match.get(k, "") for k in ("text", "rule_name", "replacement", "keyword"))
    digest = hashlib.sha256(repr(data).encode("utf-8")).hexdigest()
    return f'{match.get("start")}:{match.get("end")}:{digest}'


def word_review_hits(entry, hits):
    decisions = entry.get("_review", {})
    removed = entry.setdefault("_review_removed", {})
    for hit in hits:
        if decisions.get(word_match_key(hit)) == "excluded":
            removed[word_match_key(hit)] = hit
    return [hit for hit in hits if decisions.get(word_match_key(hit)) != "excluded"]


class WordReviewStore:
    """Only hashes/offsets/decisions are stored; no plaintext or mappings."""
    def __init__(self, source, base_dir):
        self.source = Path(source)
        key = hashlib.sha256(os.path.normcase(os.path.abspath(source)).encode()).hexdigest()[:24]
        self.path = Path(base_dir) / ("word-review-" + key + ".pgreview.json")

    def fingerprint(self):
        digest = hashlib.sha256()
        with self.source.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def load(self):
        try:
            if self.path.stat().st_size > 1024 * 1024:
                return {}
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("version") != 1 or data.get("fingerprint") != self.fingerprint():
                return {}
            result = data.get("decisions", {})
            if not isinstance(result, dict) or len(result) > 100000:
                return {}
            return {key: value for key, value in result.items() if isinstance(key, str) and isinstance(value, dict)
                    and all(isinstance(k, str) and v in ("confirmed", "excluded") for k, v in value.items())}
        except (OSError, ValueError, TypeError):
            return {}

    def save(self, word_data):
        from .export_transaction import AtomicExport
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        decisions = {key: entry["_review"] for key, entry in word_data.items() if entry.get("_review")}
        data = {"version": 1, "fingerprint": self.fingerprint(), "decisions": decisions}
        with AtomicExport(self.path) as output:
            output.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            output.commit()

    def delete(self):
        self.path.unlink(missing_ok=True)
