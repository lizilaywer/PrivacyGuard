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


def _preview_meta(info):
    from .watermark_proposals import PREVIEW_ORIGINS
    if isinstance(info, dict) and info.get("origin") in PREVIEW_ORIGINS:
        return {k: info[k] for k in ("origin", "kind") if info.get(k)}
    return {}


def _preview_flags(info):
    origin = _preview_meta(info).get("origin")
    return {"needs_preview": True, origin: True} if origin else {}


def _choice_key(info):
    """First rectangles may coincide for a word and a longer wrapped phrase."""
    from .pdf_hits import token
    prefix = {"watermark": "wm:", "ink": "ink:", "enhance": "enh:"}.get(_preview_meta(info).get("origin"), "")
    return prefix + token(info.get("parts", [info["geometry"]]), info.get("rule", ""),
                 info.get("rule_id", ""), info.get("replace_text", ""),
                 info.get("action") == "targeted")


def _hit_choice(group):
    from .pdf_hits import reading_turn, value
    hit = group[0]
    return {"geometry": geometry(hit), "parts": [geometry(h) for h in group],
            **_preview_meta(hit),
            **({"reading_turn": reading_turn(hit)} if reading_turn(hit) else {}),
            "action": value(hit, "action"), "review_hint": value(hit, "review_hint"),
            "replace_text": next((value(h, "replace_text") for h in group if value(h, "replace_text")), ""),
            "rule": value(hit, "rule"), "rule_id": value(hit, "rule_id"), "group": value(hit, "group"),
            "conflict": any(value(h, "conflict") for h in group)}


def pdf_review_hits(entry, hits, fingerprint, *, targeted=False):
    """Only reuse a decision for the same revision, parts, rule and label."""
    from .pdf_hits import hit_groups, value
    positions = {tuple(geometry(h)) for h in hits} if targeted else set()
    choices = {}
    for decision in entry.get("_review", []):
        if _preview_meta(decision):
            decision["stale"] = decision.get("fingerprint") != fingerprint
            continue
        if (decision.get("action") == "targeted") != targeted:
            continue
        if not targeted or tuple(decision["geometry"]) in positions:
            decision["stale"] = True
        choices[_choice_key(decision)] = decision
    result = []
    for group in hit_groups(hits):
        decision = choices.get(_choice_key(_hit_choice(group)))
        if decision and decision.get("fingerprint") == fingerprint:
            decision["stale"] = False
            if decision["state"] == "excluded":
                continue
            if decision["state"] == "confirmed" and value(group[0], "status") == "suggested":
                group = [dict(item, status="confirmed") for item in group]
        result.extend(group)
    return result


def apply_scan_groups(entry, hits, page=None, *, targeted=False, incomplete=False, keyword_replacements=None):
    """Keep proposals out of canvas masks and of the export path."""
    from .pdf_hits import add_targeted, group_key, value
    from .watermark_proposals import is_proposal, append_proposals, novel_groups
    supplemental = [h for h in hits if is_proposal(h)]
    if supplemental:
        hits = [h for h in hits if not is_proposal(h)]
    incoming = {group_key(h) for h in hits if group_key(h)}
    fingerprint = None
    if entry.get("_review"):
        fingerprint = page_fingerprint(page)
        hits = pdf_review_hits(entry, hits, fingerprint, targeted=targeted)
    pending = [h for h in hits if value(h, "status") == "suggested"]
    active = [h for h in hits if value(h, "status") != "suggested"]
    old = entry.get("_pending", [])
    keep = [h for h in old if value(h, "kind") == "deep"
            or (value(h, "action") == "targeted") != targeted
            or ((targeted or incomplete) and group_key(h) not in incoming)]
    if old or pending:
        entry["_pending"] = keep + pending
    if targeted:
        count = add_targeted(entry, active)
    else:
        entry["ocr"][:] = active
        count = len(active)
    if any(is_proposal(h) for h in keep):
        prior = [h for h in keep if is_proposal(h)]
        other = [h for h in entry["_pending"] if not is_proposal(h)]
        entry["_pending"] = other + novel_groups(entry["ocr"] + entry["manual"] + other, prior)
    if supplemental or (keyword_replacements and entry.get("_pending")):
        append_proposals(entry, supplemental, fingerprint, keyword_replacements=keyword_replacements,
                         targeted=targeted)
    return count


def pending_count(data):
    from .pdf_hits import hit_groups
    return sum(len(hit_groups(entry["_pending"])) for entry in (data or {}).values()
                if isinstance(entry, dict) and entry.get("_pending"))


def pending_message(data):
    count = pending_count(data)
    if not count:
        return ""
    origins = {_preview_meta(h).get("origin") for entry in data.values()
               if isinstance(entry, dict) for h in entry.get("_pending", ())}
    sources = [name for key, name in (("ink", "印章或签字"), ("enhance", "增强补读"),
                                     ("watermark", "水印补读")) if key in origins]
    kind = ("待确认项（含" + "、".join(sources) + "）") if sources else "跨行或关联候选"
    return f"还有 {count} 处{kind}尚未确认。这些位置尚未遮罩，继续导出不会应用待确认标记。请在「脱敏复核」中核对。"


def conflict_message(resolved):
    """One count per visible hit, without putting chosen words into the report."""
    from .pdf_hits import hit_groups, value
    pages = []
    count = 0
    for page, entry in resolved.items():
        n = sum(any(value(h, "conflict") for h in group)
                for k in ("ocr", "manual") for group in hit_groups(entry[k]))
        if n:
            pages.append(page + 1)
            count += n
    if not count:
        return ""
    numbers = "、".join(map(str, sorted(pages)[:10])) + ("…" if len(pages) > 10 else "")
    return (f"第 {numbers} 页有 {count} 处替换规则重叠，已保留全部遮罩范围。"
            "同一处按预览只处理一次，优先使用手工标记，其次使用已确认的完整词。")


def forget_removed_confirmations(entry):
    """Right-click deletion must not reconfirm a wrapped name on a future scan."""
    from .pdf_hits import hit_groups
    if not entry.get("_review"):
        return
    active = {_choice_key(_hit_choice(group)) for k in ("ocr", "manual")
              for group in hit_groups(entry.get(k, []))}
    entry["_review"][:] = [d for d in entry["_review"]
                           if d.get("state") != "confirmed" or _choice_key(d) in active]


def scan_notice(data, *, include_pending=True):
    """Distinguish proposed masks from masks already applied with a warning."""
    from .pdf_hits import value
    from .helpers_pdf import effective_pdf_export_masks
    pending = "\n".join(filter(None, (pending_message(data) if include_pending else "",
                        conflict_message(effective_pdf_export_masks(data or {})))))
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
    choice_key = row.get("choice_key")
    if state == "restore":
        matches = [d for d in decisions if d.get("geometry") == row["geometry"]
                   and (not choice_key or choice_key == _choice_key(d))]
        prior = matches[0] if len(matches) == 1 else None
        if (not prior or prior.get("stale") or prior["state"] != "excluded"
                or prior["fingerprint"] != fingerprint):
            return False
        boxes = [QRectF(*b) for b in prior.get("parts", [prior["geometry"]])]
        label = prior.get("replace_text", "")
        params = {k: prior[k] for k in ("rule", "rule_id", "action", "origin", "review_hint", "conflict",
                                        "reading_turn") if prior.get(k)}
        if _preview_meta(prior):
            # Exclusion did not require a preview. Restore the whole proposal,
            # never bypass its normal original-page preview and confirmation.
            from .watermark_proposals import novel_groups
            restored = grouped_parts(boxes, label, prior.get("group"), status="suggested",
                                     kind=prior.get("kind", "quick"), **params)
            existing = [h for key in ("ocr", "manual", "_pending") for h in entry.get(key, ())]
            if not novel_groups(existing, restored):
                return False
            entry.setdefault("_pending", []).extend(restored)
            decisions.remove(prior)
            return True
        if len(boxes) > 1 or prior.get("group"):
            restored = grouped_parts(boxes, label, prior.get("group"), status="confirmed", **params)
            explicit = prior.get("action") == "targeted"
            entry["manual" if explicit else "ocr"].extend(restored)
            prior["state"] = "confirmed"
            return True
        else:
            entry["manual" if prior.get("action") == "targeted" else "ocr"].append(
                dict(params, rect=boxes[0], replace_text=label))
        decisions.remove(prior)
        return True
    hits = entry.get(row["source"], [])
    group = next((g for g in hit_groups(hits) if geometry(g[0]) == row["geometry"]
                  and (not row.get("group") or value(g[0], "group") == row["group"])
                  and (not choice_key or _choice_key(_hit_choice(g)) == choice_key)), None)
    if not group:
        return False
    hit = group[0]
    if row.get("parts") and row["parts"] != [geometry(h) for h in group]:
        return False
    record = dict(_hit_choice(group), state=state, fingerprint=fingerprint)
    key = _choice_key(record)
    decisions[:] = [d for d in decisions if _choice_key(d) != key]
    decisions.append(record)
    if state == "excluded" or row["source"] == "_pending":
        selected = {id(h) for h in group}
        hits[:] = [h for h in hits if id(h) not in selected]
    if row["source"] == "_pending" and state == "confirmed":
        explicit = value(hit, "action") == "targeted" or bool(_preview_meta(hit))
        destination = "manual" if explicit else "ocr"
        active = entry[destination]
        active[:] = [h for h in active if not value(hit, "group") or value(h, "group") != value(hit, "group")]
        active.extend(dict(h, status="confirmed") for h in group)
    return True


def pdf_review_rows(page, entry):
    from .pdf_hits import hit_groups, reading_turn, value
    decisions = {_choice_key(d): d for d in entry.get("_review", []) if not d.get("stale")}
    for source in ("ocr", "manual", "_pending"):
        for index, group in enumerate(hit_groups(entry.get(source, []))):
            hit = group[0]
            position = geometry(hit)
            key = _choice_key(_hit_choice(group))
            decision = decisions.get(key, {}) if source == "ocr" else {}
            label = value(hit, "rule") or ("手工标记" if source == "manual" else "自动识别")
            if len(group) > 1:
                label += f" · {len(group)} 段"
            if source == "_pending":
                if value(hit, "origin") == "watermark":
                    label = ("补读跨行 · " if len(group) > 1 else "水印补读 · ") + label
                elif value(hit, "origin") == "ink":
                    label = "疑似" + label
                elif value(hit, "origin") == "enhance":
                    label = "增强补读 · " + label
                else:
                    label = ("跨行待确认 · " if len(group) > 1 else "关联待确认 · ") + label
            if value(hit, "conflict"):
                label += " · 多条替换规则"
            hint = value(hit, "review_hint")
            if hint and not (source == "_pending" and (hint == "跨行" or value(hit, "origin") in ("ink", "enhance"))):
                label += " · " + hint
            yield {"page": page, "source": source, "index": index, "geometry": position, "choice_key": key,
                   **_preview_flags(hit),
                   "parts": [geometry(h) for h in group], "group": value(hit, "group"),
                   **({"reading_turn": reading_turn(hit)} if reading_turn(hit) else {}),
                   "reason": hint or label, "check_bounds": hint.startswith("图片框"),
                   "label": f"第 {page+1} 页 · " + label,
                   "state": "confirmed" if source == "manual" or value(hit, "status") == "confirmed"
                   else decision.get("state", "pending")}
    for d in entry.get("_review", []):
        if d.get("state") == "excluded":
            stale = d.get("stale", False)
            yield {"page": page, "source": "status" if stale else "ocr", "geometry": d["geometry"],
                   "choice_key": _choice_key(d),
                   **_preview_flags(d),
                   **({"reading_turn": reading_turn(d)} if reading_turn(d) else {}),
                   "parts": d.get("parts", [d["geometry"]]), "state": "stale" if stale else "excluded",
                   "label": f"第 {page+1} 页 · " + ("原排除已失效，请重新复核" if stale else "已排除位置")
                            + (" · " + d["rule"] if isinstance(d.get("rule"), str) and d["rule"] else "")}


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
    removed = entry["_review_removed"] = {}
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
