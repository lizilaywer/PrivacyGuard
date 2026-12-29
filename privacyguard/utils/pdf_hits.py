# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""PDF mask geometry shared by scan, review, preview, report and export.

One hit can own several rectangles. Never bridge whitespace between distinct
lines. A group writes its label once, preferring the first segment with enough room.
"""
from collections import defaultdict
from hashlib import sha256
from PyQt6.QtCore import QRectF


def rect_of(hit):
    return hit.get("rect") if isinstance(hit, dict) else hit


def value(hit, name, default=""):
    return hit.get(name, default) if isinstance(hit, dict) else default


def reading_turn(hit):
    """Degrees clockwise on display. Unannotated legacy labels are horizontal."""
    turn = value(hit, "reading_turn", 0)
    return turn if type(turn) is int and turn in (90, 180, 270) else 0


def token(*values):
    return sha256(repr(values).encode("utf8")).hexdigest()[:24]


def group_key(hit):
    return value(hit, "group") or None


def is_mark(hit):
    """These graphic rules are independent decisions even inside a word box."""
    return value(hit, "origin") == "ink" or value(hit, "rule") in ("印章", "签名手印")


def hit_groups(hits):
    """Stable order, including legacy standalone QRectFs."""
    groups = {}
    for index, hit in enumerate(hits):
        key = (group_key(hit), value(hit, "action") == "targeted") if group_key(hit) else index
        groups.setdefault(key, []).append(hit)
    return list(groups.values())


def grouped_parts(parts, replacement, group="", **meta):
    """Place a label once even for a crop splitting one existing mask."""
    if not parts:
        return []
    boxes = [rect_of(part) for part in parts]
    if not group:
        group = token([tuple(round(x, 3) for x in r.getRect()) for r in boxes])
    anchor = max(range(len(parts)), key=lambda n: boxes[n].width() * boxes[n].height())
    # In an ordinary horizontal split a short alias belongs at the start.
    # For a rotated page, use the most spacious segment.
    w, h = boxes[0].width(), boxes[0].height()
    if reading_turn(meta) % 180:
        w, h = h, w
    if w >= 6 * len(replacement or "") + 1 and h >= 7:
        anchor = 0
    result = []
    for index, (part, rect) in enumerate(zip(parts, boxes)):
        info = dict(part) if isinstance(part, dict) else {}
        info.update(meta)
        info.update(rect=QRectF(rect), group=group, part=index,
                    replace_text=replacement if index == anchor else "")
        result.append(info)
    return result


def remove_group(hits, index):
    group = group_key(hits[index])
    if not group:
        del hits[index]
    else:
        hits[:] = [hit for hit in hits if group_key(hit) != group]


def _overlap(a, b):
    if a is None or b is None or not a.intersects(b):
        return False
    if a.contains(b) or b.contains(a):
        return True
    inter = a.intersected(b)
    width = min(a.width(), b.width())
    height = min(a.height(), b.height())
    if width <= 0 or height <= 0:
        return False
    # Same horizontal or vertical run. Corner overlaps never create big boxes.
    return ((inter.height() >= .82 * height and inter.width() >= .16 * width
             and max(a.height(), b.height()) <= 1.35 * height)
            or (inter.width() >= .82 * width and inter.height() >= .16 * height
                and max(a.width(), b.width()) <= 1.35 * width))


def _coalesce(primary, secondary, *, topmost=False):
    a, b = rect_of(primary), rect_of(secondary)
    if a == b and topmost:
        return primary
    result = dict(primary) if isinstance(primary, dict) else {}
    result["rect"] = a.united(b)
    left, right = value(primary, "replace_text"), value(secondary, "replace_text")
    if not left and right and not topmost:
        result["replace_text"] = right
    if not topmost and reading_turn(secondary) and (not left or left == right) and "reading_turn" not in result:
        result["reading_turn"] = reading_turn(secondary)
    if (left and right and left != right) or value(secondary, "conflict"):
        result["conflict"] = True
    if not result.get("review_hint") and value(secondary, "review_hint"):
        result["review_hint"] = value(secondary, "review_hint")
    if not result.get("rule") and value(secondary, "rule"):
        result["rule"] = value(secondary, "rule")
    return result


def _same_part(item, old, rect, prev, topmost):
    if group_key(item) != group_key(old) or value(item, "part") != value(old, "part"):
        return False
    if rect == prev:
        return True
    # Review restore stores x/y/width/height to four decimal places. A rescan
    # can therefore differ by up to .0001 pt at the far edges. Coalesce these
    # copies by union, keeping the new label and both original extents.
    if not topmost or value(item, "action") != "targeted" or value(old, "action") != "targeted":
        return False
    return all(abs(a-b) <= .000101 for a, b in zip(rect.getCoords(), prev.getCoords()))


def merge_rectangles(items, *, topmost=False, iou=None):
    """Preserve the union even when a short hit was the first to arrive.

    Work in narrow horizontal bands to avoid comparing every pair of hits in
    a long table. Explicit multi-part hits stay separate; duplicate
    parts from a restored targeted scan retain the union of both extents.
    """
    if not items or len(items) == 1:
        return items
    kept = []
    by_band = defaultdict(set)
    broad = set()
    for item in items:
        rect = rect_of(item)
        if rect is None or not rect.isValid():
            kept.append(item)
            continue
        first, last = int(rect.top() // 36), int(rect.bottom() // 36)
        if last - first > 128:
            indices = range(len(kept))
        else:
            indices = sorted(set().union(broad, *(by_band[n] for n in range(first, last+1))))
        matches = []
        for idx in indices:
            old = kept[idx]
            if old is None or rect_of(old) is None:
                continue
            prev = rect_of(old)
            if group_key(item) or group_key(old):
                if _same_part(item, old, rect, prev, topmost):
                    matches.append(idx)
                continue
            # Both passes of scan dedup must keep the source boxes. A repeated
            # delivery of the same mark on an incomplete page is idempotent.
            if not topmost and (is_mark(item) or is_mark(old)):
                if (value(item, "rule") == value(old, "rule")
                        and value(item, "origin") == value(old, "origin")
                        and all(abs(a-b) <= .000101 for a, b in zip(rect.getCoords(), prev.getCoords()))):
                    matches.append(idx)
                continue
            if not _overlap(rect, prev):
                continue
            if iou is not None:
                inter = rect.intersected(prev)
                area = inter.width() * inter.height()
                union = rect.width()*rect.height() + prev.width()*prev.height() - area
                if union <= 0 or area < iou * union:
                    continue
            matches.append(idx)
        if matches:
            index = matches[0]
            item = _coalesce(kept[index], item, topmost=topmost)
            for idx in matches[1:]:
                item = _coalesce(item, kept[idx], topmost=topmost)
                kept[idx] = None
            kept[index] = item
            rect = rect_of(item)
            first, last = int(rect.top() // 36), int(rect.bottom() // 36)
        else:
            index = len(kept)
            kept.append(item)
        if last - first > 128:
            broad.add(index)
        else:
            for n in range(first, last+1):
                by_band[n].add(index)
    return [hit for hit in kept if hit is not None]


def _resolve_groups(manual, auto):
    """Connect logical hits on shared ink, never span whitespace between rows.

    Order within a manual layer is the user's edit order. In an automatic
    layer a complete, confirmed phrase beats its fragments. Preserve the
    individual source hits for review, undo and later edits.
    """
    groups = [("manual", group) for group in reversed(hit_groups(manual))]
    groups.extend(("ocr", group) for group in sorted(
        reversed(hit_groups(auto)), key=len, reverse=True))
    graphics = {i for i, (_, g) in enumerate(groups) if is_mark(g[0])}
    plain = {i for i, (_, g) in enumerate(groups)
             if len(g) == 1 and not value(g[0], "replace_text")} if graphics else set()
    covered = set()
    parents = list(range(len(groups)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    boxes = [(i, rect_of(h)) for i, (_, group) in enumerate(groups) for h in group
             if rect_of(h) is not None]
    active = []
    for i, box in sorted(boxes, key=lambda pair: pair[1].top()):
        active = [(j, other) for j, other in active if other.bottom() > box.top()]
        for j, other in active:
            # Even containment is not a group edge: a word inside two
            # offset marks would indirectly join them and fill the corners.
            # Hide redundant single boxes only at output, preserving all
            # the source decisions and any later multi-part text matches.
            if i in graphics or j in graphics:
                if i != j and i in plain and j in plain:
                    if box.getCoords() == other.getCoords():
                        covered.add(max(i, j))
                    elif box.contains(other):
                        covered.add(j)
                    elif other.contains(box):
                        covered.add(i)
                continue
            if i != j and _overlap(box, other):
                a, b = root(i), root(j)
                parents[max(a, b)] = min(a, b)
        active.append((i, box))

    components = defaultdict(list)
    for i in range(len(groups)):
        components[root(i)].append(groups[i][1])
    visible = {"manual": [], "ocr": []}
    for i, component in reversed(components.items()):
        kind, chosen = groups[i]
        if len(component) == 1:
            if i not in covered:
                visible[kind].extend(chosen)
            continue
        labels = [next((value(h, "replace_text") for h in group
                        if value(h, "replace_text")), "") for group in component]
        meta = dict(chosen[0]) if isinstance(chosen[0], dict) else {}
        for key in ("rect", "group", "part", "replace_text"):
            meta.pop(key, None)
        if (len(set(labels)) > 1 or
                any(value(h, "conflict") for group in component for h in group)):
            meta["conflict"] = True
        # Only merge aligned rectangles. Separate lines stay separate even
        # though they share one replacement and one report entry.
        pieces = merge_rectangles([rect_of(h) for group in component for h in group])
        if len(pieces) > 1:
            visible[kind].extend(grouped_parts(pieces, labels[0], group_key(chosen[0]), **meta))
        else:
            visible[kind].append(dict(meta, rect=rect_of(pieces[0]), replace_text=labels[0]))
    return visible


def effective_entry(entry):
    """Manual masks win labels, never reduce coverage of an automatic hit."""
    manual, auto = entry.get("manual", []), entry.get("ocr", [])
    if any(group_key(h) or is_mark(h) for layer in (manual, auto) for h in layer):
        return _resolve_groups(manual, auto)
    if not manual or (len(manual) == 1 and not auto):
        return {"manual": manual, "ocr": auto}
    # Mark sources only in local copies. Never change canvas-owned lists.
    chosen = []
    seen = set()
    for kind in ("manual", "ocr"):
        for item in reversed(entry.get(kind, [])):
            rect = rect_of(item)
            if rect is None:
                continue
            key = tuple(round(x, 4) for x in rect.getRect())
            if key in seen:
                continue
            seen.add(key)
            copy = dict(item) if isinstance(item, dict) else {"rect": item, "_bare": True}
            chosen.append(dict(copy, _kind=kind))
    result = {"ocr": [], "manual": []}
    for item in merge_rectangles(chosen, topmost=True):
        kind = item.pop("_kind")
        bare = item.pop("_bare", False)
        result[kind].append(item["rect"] if bare and len(item) == 1 else item)
    for hits in result.values():
        hits.reverse()
    return result


def add_targeted(entry, incoming):
    """Latest explicit choice wins; manual masks already present never shrink."""
    manual = entry["manual"]
    before = sum(len(hit_groups(group)) for group in effective_entry(entry).values())
    updated = merge_rectangles(list(reversed(incoming)) + list(reversed(manual)), topmost=True)
    manual[:] = reversed(updated)
    after = sum(len(hit_groups(group)) for group in effective_entry(entry).values())
    return max(0, after-before)
