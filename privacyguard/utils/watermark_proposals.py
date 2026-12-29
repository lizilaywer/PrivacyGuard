# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Position-only OCR proposals. Never merge a proposal into a first-pass mask."""

import math

from .pdf_hits import grouped_parts, hit_groups, is_mark, reading_turn, rect_of, token, value


# All supplemental checks must follow the original-page preview contract,
# including restoration of a previously excluded proposal.
PREVIEW_ORIGINS = ("watermark", "ink", "enhance")


def is_proposal(hit):
    return value(hit, "origin") in PREVIEW_ORIGINS and value(hit, "status") == "suggested"


def _same(a, b, vertical):
    overlap = a.intersected(b)
    if not overlap.isValid():
        return False
    # A diagonal watermark can stretch only one side of the original line
    # box. Require near containment along both axes and one similar dimension.
    def close(x, y, length):
        return length >= .68 * max(x, y)

    similar_x = close(a.width(), b.width(), overlap.width())
    similar_y = close(a.height(), b.height(), overlap.height())
    if similar_x and similar_y:
        return True
    if ((similar_x or similar_y) and overlap.width() >= .82 * min(a.width(), b.width())
            and overlap.height() >= .82 * min(a.height(), b.height())):
        return True

    def axes(rect):
        wh = (rect.width(), rect.height())
        return wh[::-1] if vertical else wh

    # Compare along the reading direction. On heavily printed overlays the
    # first box can shift by almost half a word and grow to two line heights.
    u, v = axes(a)
    x, y = axes(b)
    du, dv = axes(overlap)
    delta = a.center() - b.center()
    along, across = (delta.y(), delta.x()) if vertical else (delta.x(), delta.y())
    return (min(u, x) >= .80 * max(u, x) and du >= .50 * min(u, x)
            and dv >= .72 * min(v, y) and abs(along) <= .50 * max(u, x)
            and abs(across) <= .35 * max(v, y))


def _valid(group):
    return (1 <= len(group) <= 2 and value(group[0], "group")
            and all(is_proposal(h) and h.get("part") == i and h.get("rule_id")
                    and h.get("rule_id") == group[0]["rule_id"]
                    and rect_of(h) is not None and rect_of(h).isValid()
                    and all(map(math.isfinite, rect_of(h).getCoords()))
                    for i, h in enumerate(group)))


def novel_groups(existing, incoming):
    """Discard duplicate groups as a whole. Never cut a two-part match in half."""
    if not incoming:
        return []
    by_band = {}
    groups = set()

    def remember(group):
        if value(group[0], "group"):
            groups.add(group[0]["group"])
        for hit in group:
            rect = rect_of(hit)
            if (rect is not None and rect.isValid() and rect.height() <= 4096
                    and all(map(math.isfinite, rect.getCoords()))):
                for n in range(int(rect.top() // 32), int(rect.bottom() // 32) + 1):
                    by_band.setdefault(n, []).append(hit)

    def covered(hit):
        rect = rect_of(hit)
        if rect.height() > 4096:
            return False
        for n in range(int(rect.top() // 32), int(rect.bottom() // 32) + 1):
            for old in by_band.get(n, ()):
                prior = rect_of(old)
                # A text match and a stamp may cover the same ink. Excluding
                # one later must not silently suppress the other's proposal.
                if is_mark(hit) != is_mark(old):
                    continue
                if is_mark(hit) and value(hit, "rule") != value(old, "rule"):
                    continue
                if prior.contains(rect):
                    return True
                if is_mark(hit):
                    # A similar but shorter handprint box can leave the end
                    # of a signature outside. Never dedup it by IoU alone.
                    continue
                if ((value(old, "rule_id") == value(hit, "rule_id")
                     or not value(old, "rule_id") and value(old, "rule") == value(hit, "rule"))
                        and value(old, "reading_turn", 0) == value(hit, "reading_turn", 0)
                        and _same(rect, prior, value(hit, "reading_turn") in (90, 270))):
                    return True
        return False

    for group in hit_groups(existing):
        remember(group)
    result = []
    for group in hit_groups(incoming):
        if not _valid(group) or group[0]["group"] in groups or all(covered(h) for h in group):
            continue
        result.extend(group)
        remember(group)
    return result


def append_proposals(entry, hits, fingerprint, *, keyword_replacements=None, targeted=False):
    """Return the number of pending groups added or updated on a verified page."""
    from .literal_keywords import KEYWORD_RULE
    from .review_decisions import _choice_key, _hit_choice, geometry
    pending = entry.get("_pending", [])
    existing = [hit for key in ("ocr", "manual") for hit in entry.get(key, ())]
    excluded = {_choice_key(d) for d in entry.get("_review", ())
                if d.get("state") == "excluded" and d.get("fingerprint") == fingerprint}

    # A second lookup can change just the replacement (including clearing it).
    # Only supersede an unconfirmed reread for the same rule and every part
    # of the same occurrence. The looser overlap test is for deduplication only.
    def occurrence(group):
        return (tuple(value(group[0], k) for k in ("action", "rule", "rule_id")), reading_turn(group[0]),
                tuple(tuple(geometry(h)) for h in group))

    fresh = novel_groups(existing + [h for h in pending if not is_proposal(h)], hits)
    candidates = [g for g in hit_groups(fresh) if _choice_key(_hit_choice(g)) not in excluded]
    revised = {}
    if pending and (candidates or keyword_replacements):
        latest = {occurrence(g): g for g in candidates}
        labels = None
        for old in hit_groups(pending):
            if not _valid(old):
                continue
            group = latest.get(occurrence(old))
            first = old[0]
            # A short automatic pass may miss a row found by a previous deep
            # read. Bind only single literal terms from this exact operation.
            if (not group and keyword_replacements and not value(first, "conflict")
                    and value(first, "action") == ("targeted" if targeted else "scan")
                    and value(first, "rule") == ("全文查找" if targeted else KEYWORD_RULE)):
                if labels is None:
                    labels = {token((term,)): text or "" for term, text in keyword_replacements.items()}
                label = labels.get(first["rule_id"])
                if label is not None and label != _hit_choice(old)["replace_text"]:
                    group = grouped_parts(old, label, first["group"], reading_turn=reading_turn(first))
            if (group and _hit_choice(old)["replace_text"] != _hit_choice(group)["replace_text"]
                    and _choice_key(_hit_choice(group)) not in excluded):
                revised.update((id(a), b) for a, b in zip(old, group))
    if revised:
        pending[:] = [revised.get(id(h), h) for h in pending]
    groups = hit_groups(novel_groups(pending, [h for g in candidates for h in g])) if pending else candidates
    if groups:
        entry.setdefault("_pending", []).extend(h for g in groups for h in g)
    # A changed replacement also needs a new undo snapshot on page supplements.
    return len(groups) + len(hit_groups(revised.values()))
