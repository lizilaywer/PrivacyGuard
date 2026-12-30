# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Full literal keywords shared by selection, settings, scan and bookmarks."""

import re


_HAN = re.compile(r"[\u3400-\u9fff]")
_SPACE = r"[^\S\r\n]"
KEYWORD_RULE = "自定义关键词"


def configured_keywords(legacy_text, rules):
    """Prefer explicit rows. The older string format stores one phrase per line."""
    if not isinstance(rules, list) or not rules:
        if not isinstance(legacy_text, str):
            return {}
        return dict.fromkeys(line.strip() for line in legacy_text.splitlines() if line.strip())
    result = {}
    for row in rules:
        if not isinstance(row, dict) or not row.get("enabled", True):
            continue
        find = row.get("find")
        if isinstance(find, str) and find.strip():
            replace = row.get("replace")
            result[find.strip()] = replace if isinstance(replace, str) else ""
    return result


def keyword_choice(terms, replacements, fallback=""):
    """按原文命中顺序选择一次替换，并标记有不同替换词的重叠范围。"""
    if not terms:
        return fallback, False
    choice = replacements.get(terms[0]) or fallback
    conflict = any((replacements.get(term) or fallback) != choice for term in terms[1:])
    return choice, conflict


def compile_keyword_patterns(terms):
    patterns = []
    for term in terms:
        if not term.strip():
            continue
        chars = re.findall(r"\S", term)
        if not chars:
            continue
        parts = []
        previous = None
        for match in re.finditer(r"\S", term):
            char = match.group()
            if previous is not None:
                if _HAN.fullmatch(previous.group()) or _HAN.fullmatch(char):
                    parts.append(_SPACE + "*")
                elif match.start() > previous.end():
                    parts.append(_SPACE + "+")
            parts.append(re.escape(char))
            previous = match
        if _HAN.search(term):
            if chars[0].isdecimal():
                parts.insert(0, r"(?<!\d)")
            if chars[-1].isdecimal():
                parts.append(r"(?!\d)")
        patterns.append((term, re.compile("".join(parts), re.IGNORECASE)))
    return patterns


def keyword_components(text, patterns):
    """Group intersecting phrases, keeping adjacent occurrences independent."""
    matches = []
    for term, pattern in patterns:
        at = 0
        while at < len(text):
            match = pattern.search(text, at)
            if match is None:
                break
            matches.append((match.start(), match.end(), term))
            # Include self-overlap without rescanning disjoint preceding text.
            at = match.start() + 1
    left = right = -1
    terms = []
    for start, end, term in sorted(matches, key=lambda value: (value[0], -value[1])):
        if start >= right:
            if terms:
                yield left, right, terms
            left, terms = start, []
        if term not in terms:
            terms.append(term)
        right = max(right, end)
    if terms:
        yield left, right, terms


def iter_keyword_matches(text, patterns):
    """Cover every matched character and write once per connected interval."""
    for left, right, terms in keyword_components(text, patterns):
        yield left, right, terms[0]
