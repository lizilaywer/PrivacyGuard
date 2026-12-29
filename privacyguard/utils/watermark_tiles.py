# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Prove a repeated text overlay using the unbounded text device.

A visible hit alone never grants access to other text outside the crop box.
Keep all text local to one page. Return indices and an uncertainty flag only.
"""
from collections import Counter, defaultdict
import math
import re

_NUMBER = re.compile(r"[0-9]{8,20}")
_ROLE = re.compile(r"(?:律师执业|律师|执业)证(?:书)?号|律师")
_SEPARATORS = str.maketrans("", "", "()[]{}【】〔〕「」《》〈〉:|·•/._-—–‐‑−\u200b\ufeff")
_PERSON = re.compile(r"[\u3400-\u9fff]{2,6}")
_RECORD = re.compile(r"年度|日期|年月|表格|栏位|小计|合计|总计|签章|签收|印章|签署|预算|科目|余额|数量")
_MAX_TILES = 512
PROTECTED_RUNS = frozenset(("credential", "pattern", "overlay"))


def is_record(text, field):
    """Check normalized field labels consistently across both tile detectors."""
    compact = text.translate(_SEPARATORS)
    return bool(field.search(compact) or _RECORD.search(compact))


def identity(text, field=None):
    """Parse a normalized *hint* in either order. Never use it to equate two PDF operands."""
    if not 10 <= len(text) <= 80:
        return None
    simple = _ROLE.sub("", text.translate(_SEPARATORS))
    number = _NUMBER.search(simple)
    if not number or (number.start() and number.end() != len(simple)):
        return None
    if len(number[0]) < 15 and "律师" not in text and "执业" not in text:
        return None
    name = simple[:number.start()] or simple[number.end():]
    if not _PERSON.fullmatch(name):
        return None
    if field is not None and is_record(name, field):
        return None
    return name, number[0]


def candidate(text, spans, field):
    """Return a profile only for diagonal, light text already checked for ink."""
    if identity(text, field):
        return "identity"
    # Unknown wording needs independent evidence across the paper margins.
    # Exclude opaque headers, field names, isolated numbers and date labels.
    compact = text.translate(_SEPARATORS)
    if (len(compact) >= 4 and all(s.get("alpha", 255) <= 96 for s in spans)
            and not is_record(compact, field)
            and not re.search(r"[0-9][年月日]", text)
            and sum(c.isalpha() for c in text) >= 2):
        return "background"
    return None


def central_identity(line, rect, text):
    """No grid: require a large, pale, central credential with a specific format."""
    name, number = identity(text)
    if not ((len(name) <= 4 and len(number) == 17) or "律师" in text or "执业" in text):
        return False
    x0, y0, x1, y1 = line["bbox"]
    return (all(s["size"] >= 24 and s.get("alpha", 255) <= 96 for s in line["spans"])
            and max(x1-x0, y1-y0) >= min(rect.width, rect.height) * .48
            and abs((x0+x1)/2 - rect.width/2) <= rect.width * .22
            and abs((y0+y1)/2 - rect.height/2) <= rect.height * .22)


def _regular(points, *, allow_margin=False, credential=False):
    if len(points) < 4 or len(points) > _MAX_TILES:
        return False
    # Repeated passes are evidence only if the exact same number of
    # impressions is present at *every* origin. Never round away a stray.
    cells = Counter(map(tuple, points))
    overprint = len(cells) < len(points)
    if overprint:
        if not credential or len(set(cells.values())) != 1 or max(cells.values()) > 4:
            return False
        points = list(cells)
    axes = []
    for values in zip(*points):
        clusters = []
        indices = {}
        for v in sorted(values):
            if not math.isfinite(v):
                return False
            if not clusters or v - clusters[-1] > .2:
                clusters.append(v)
            indices[v] = len(clusters) - 1
        if len(clusters) < (3 if overprint else 2):
            return False
        gaps = [b - a for a, b in zip(clusters, clusters[1:])]
        step = sorted(gaps)[len(gaps) // 2]
        if step < 32:
            return False
        for i, gap in enumerate(gaps):
            # Whole-point PDF writers round adjacent translations separately.
            # Only a complete outer row/column can have a shifted margin.
            margin = allow_margin and len(gaps) >= 3 and i in (0, len(gaps)-1)
            # Multi-pass stamps may have non-uniform spacing. Require
            # at least 3 x 3 cells, aligned rows/columns and no holes.
            tolerance = .15 if overprint else (.08 if margin else 0.)
            if abs(gap-step) > max(1.1, step * tolerance):
                return False
        axes.append((indices, len(clusters)))
    (xs, nx), (ys, ny) = axes
    return nx * ny == len(points) == len({(xs[x], ys[y]) for x, y in points})


def appearance(line, span_text):
    """Exact layout, ink and string, excluding translation only."""
    return (line["dir"], line["wmode"], tuple(
        (span_text(s), s["font"], s["size"], s["flags"], s["color"], s.get("alpha"),
         s.get("char_flags")) for s in line["spans"]))


def patterns(lines, rect, groups, span_text):
    """Require a visible grid first. For unfamiliar phrases also prove overscan.

    Do not reinterpret a table of repeated slanted captions as a watermark.
    One additional pass over the page suffices for *all* candidate styles.
    """
    results, backgrounds = set(), {}
    for (profile, _style, _text), indices in groups.items():
        if not 4 <= len(indices) <= _MAX_TILES:
            continue
        points = [lines[i]["spans"][0]["origin"] for i in indices]
        xs, ys = zip(*points)
        if (max(xs) - min(xs) <= rect.width * .18 or max(ys) - min(ys) <= rect.height * .18
                or not _regular(points, allow_margin=True, credential=profile == "identity")):
            continue
        signature = appearance(lines[indices[0]], span_text)
        if any(appearance(lines[i], span_text) != signature for i in indices):
            continue
        if profile == "identity":
            results.update(indices)
        else:
            backgrounds[signature] = indices, []
    if backgrounds:
        for line in lines:
            if min(map(abs, line["dir"])) < .34:
                continue
            entry = backgrounds.get(appearance(line, span_text))
            if entry is not None:
                entry[1].append(line["spans"][0]["origin"])
        for indices, points in backgrounds.values():
            if len(points) < 12 or len(points) <= len(indices) or not _regular(points, allow_margin=True):
                continue
            xs, ys = zip(*points)
            edges = (min(xs) < rect.x0, max(xs) > rect.x1, min(ys) < rect.y0, max(ys) > rect.y1)
            if (sum(edges) >= 3 and max(xs) - min(xs) >= rect.width
                    and max(ys) - min(ys) >= rect.height):
                results.update(indices)
    return results


def extend(lines, rect, targets, *, credential, field, key, span_text, visible, light):
    """Allow a complete rectangular grid with an independently visible subgrid.

    If another copy cannot be attributed, do not let the old bisection path
    remove just the visible subset and announce success.
    """
    anchors = defaultdict(list)
    for i, reason in targets.items():
        if reason in PROTECTED_RUNS:
            anchors[key("".join(map(span_text, lines[i]["spans"])))].append(i)
    peers = defaultdict(list)
    if len(anchors) > _MAX_TILES:
        return set(), True
    numbers = {match[0] for text in anchors for match in _NUMBER.finditer(text.translate(_SEPARATORS))}
    names = set()
    for text, indices in anchors.items():
        # An opaque caption may repeat the same ID as a pale stamp. Text
        # equality alone does not authorize removal of both.
        if len({all(light(s) for s in lines[i]["spans"]) for i in indices}) > 1:
            return set(), True
        parts = identity(text)
        if parts:
            names.add(parts[0])
    # Fragments only veto a cut. Never infer an extra target from a prefix.
    fragments = {part for n in numbers for k in range(6, len(n))
                 for part in (n[:k], n[-k:])}
    for i, line in enumerate(lines):
        if i in targets:
            continue
        x0, y0, x1, y1 = line["bbox"]
        inside = x0 < rect.x1 and x1 > rect.x0 and y0 < rect.y1 and y1 > rect.y0
        # A diagonal's bounding box can touch the corner even when all
        # glyphs fall outside it. Do not ignore an unclassified duplicate.
        on_page = inside and visible(line)
        if on_page and (not anchors or min(map(abs, line["dir"])) < .25):
            continue
        text = key("".join(map(span_text, line["spans"])))
        if text in anchors:
            if on_page:
                return set(), True
            peers[text].append(i)
        elif not on_page:
            compact = text.translate(_SEPARATORS)
            # An orphaned part may still contain both name and a truncated
            # number. Ignore punctuation only to block, never to approve it.
            leftover = _ROLE.sub("", compact) if names else compact
            if (leftover.strip("0123456789") in names or leftover in fragments
                    or credential.fullmatch(text) or identity(text, field)
                    or any(m[0] in numbers for m in _NUMBER.finditer(compact))):
                return set(), True

    extra = set()
    for text, outside in peers.items():
        inside = anchors[text]
        group = inside + outside
        if len(group) > _MAX_TILES:
            return set(), True
        style = appearance(lines[inside[0]], span_text)
        if any(appearance(lines[i], span_text) != style for i in group):
            return set(), True
        if not all(light(s) for s in lines[inside[0]]["spans"]):
            return set(), True
        points = [lines[i]["spans"][0]["origin"] for i in group]
        identified = bool(identity(text, field))
        if not (_regular(points[:len(inside)], allow_margin=True, credential=identified)
                and _regular(points, allow_margin=True, credential=identified)):
            return set(), True
        extra.update(outside)
    return extra, False
