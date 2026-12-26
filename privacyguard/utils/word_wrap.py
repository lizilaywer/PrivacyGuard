# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Project explicit soft line breaks to a searchable view with a source map."""

from dataclasses import dataclass


@dataclass(frozen=True)
class WordProjection:
    source: str
    text: str
    offsets: list

    def span(self, start, end):
        return self.offsets[start], self.offsets[end - 1] + 1

    def remap(self, match):
        left, right = self.span(match["start"], match["end"])
        return dict(match, start=left, end=right, text=self.source[left:right], wrapped=True)


def projection(text, soft_breaks):
    """Join only explicit single text-wrapping breaks between word characters.

    Empty lines, tabs, page/column breaks, cells and paragraphs stay separate.
    """
    if not soft_breaks or "\n" not in text:
        return None
    omit = {
        i
        for i in soft_breaks
        if 0 < i < len(text) - 1 and text[i] == "\n" and text[i - 1].isalnum() and text[i + 1].isalnum()
    }
    if not omit:
        return None
    offsets = [i for i in range(len(text)) if i not in omit]
    return WordProjection(text, "".join(text[i] for i in offsets), offsets)


def exact_spans(text, term, soft_breaks=(), *, ignore_case=False):
    import re

    if not term:
        return
    pattern = re.compile(re.escape(term), re.IGNORECASE if ignore_case else 0)
    project = projection(text, soft_breaks) if "\n" not in term else None
    source = project.text if project else text
    previous = 0
    while (found := pattern.search(source, previous)) is not None:
        yield project.span(*found.span()) if project else found.span()
        previous = found.start() + 1


def search_word(entry, keyword, normalize=False):
    from .text_candidates import collect_search_hits
    from .helpers_pdf import build_search_snippet

    text = entry.get("text", "")
    project = projection(text, entry.get("_soft_breaks")) if "\n" not in keyword else None
    if not project:
        return collect_search_hits(text, keyword, normalize)
    results = []
    for i, _, value, _ in collect_search_hits(project.text, keyword, normalize):
        if not value:
            continue
        start, end = project.span(i, i + len(value))
        before, target, after = build_search_snippet(text, start, end - start)
        results.append((start, before, target, after))
    return results


def scan_matches(entry, find, names):
    """Keep original hits and add only new hits spanning a genuine soft break."""
    text = entry.get("text", "")
    hits = find(text, names)
    project = projection(text, entry.get("_soft_breaks"))
    if not project:
        return hits
    crossed = []
    for raw in find(project.text, names):
        match = project.remap(raw)
        if "\n" in match["text"]:
            crossed.append(match)
    if not crossed:
        return hits
    # Keep the long hit first when both the short prefix and full term match.
    remaining = [
        hit
        for hit in hits
        if not any(
            long.get("pattern") == hit.get("pattern") and long["start"] <= hit["start"] and hit["end"] <= long["end"]
            for long in crossed
        )
    ]
    return sorted(crossed + remaining, key=lambda m: (m["start"], -m["end"]))
