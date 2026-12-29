# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Prove a credential tile pattern using the unbounded text device.

A visible hit alone never grants access to other text outside the crop box.
Keep all text local to one page. Return indices and an uncertainty flag only.
"""
from collections import defaultdict
import math
import re

import fitz

_NUMBER = re.compile(r"[0-9]{8,20}")
_MAX_TILES = 512


def _regular(points, *, allow_margin=False):
    if len(points) < 4 or len(points) > _MAX_TILES:
        return False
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
        if len(clusters) < 2:
            return False
        gaps = [b - a for a, b in zip(clusters, clusters[1:])]
        step = sorted(gaps)[len(gaps) // 2]
        if step < 32:
            return False
        for i, gap in enumerate(gaps):
            # Whole-point PDF writers round adjacent translations separately.
            # Only a complete outer row/column can have a shifted margin.
            margin = allow_margin and len(gaps) >= 4 and i in (0, len(gaps)-1)
            if abs(gap-step) > (max(1.1, step * .08) if margin else 1.1):
                return False
        axes.append((indices, len(clusters)))
    (xs, nx), (ys, ny) = axes
    return nx * ny == len(points) == len({(xs[x], ys[y]) for x, y in points})


def appearance(line, span_text):
    """Exact layout, ink and string, excluding translation only."""
    return (line["dir"], line["wmode"], tuple(
        (span_text(s), s["font"], s["size"], s["flags"], s["color"], s.get("alpha"),
         s.get("char_flags")) for s in line["spans"]))


def extend(lines, rect, targets, *, credential, key, span_text, visible, light):
    """Allow a complete rectangular grid with an independently visible subgrid.

    If another copy cannot be attributed, do not let the old bisection path
    remove just the visible subset and announce success.
    """
    anchors = defaultdict(list)
    for i, reason in targets.items():
        if reason == "credential":
            anchors[key("".join(map(span_text, lines[i]["spans"])))].append(i)
    peers = defaultdict(list)
    numbers = {match[0] for text in anchors for match in _NUMBER.finditer(text)}
    names = {name for text in anchors for name in re.findall(r"[\u3400-\u9fff]{2,4}", text)
             if name not in ("律师", "律师执业", "执业证号")}
    for i, line in enumerate(lines):
        if i in targets:
            continue
        diagonal = min(map(abs, line["dir"])) >= .34
        if not anchors and not diagonal:
            continue
        # A diagonal's bounding box can touch the corner even when all
        # glyphs fall outside it. Do not ignore an unclassified duplicate.
        on_page = fitz.Rect(line["bbox"]).intersects(rect) and visible(line)
        if on_page and (not anchors or not diagonal):
            continue
        text = key("".join(map(span_text, line["spans"])))
        if text in anchors:
            if on_page:
                return set(), True
            peers[text].append(i)
        elif (not on_page and (text in names or any(m[0] in numbers for m in _NUMBER.finditer(text))
                               or (diagonal and credential.fullmatch(text)))):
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
        if not _regular(points[:len(inside)]) or not _regular(points, allow_margin=True):
            return set(), True
        extra.update(outside)
    return extra, False
