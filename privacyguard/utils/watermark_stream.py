# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Conservative PDF content lexer for cp40. Never search inside a string or an image.

Work with byte offsets (latin-1 is a one-to-one mapping). Anything we cannot
tokenize safely stays intact. Matrix tests only prioritize trials; they never
authorize a deletion. The caller must verify the resulting page.
"""

from dataclasses import dataclass
import re

_SPACE = re.compile(r"[\x00\t\n\f\r ]+|%[^\n\r]*")
_WORD = re.compile(r"/?[^\x00\t\n\f\r ()<>\[\]{}/%]+")
_SPECIAL = re.compile(r"[()\\]")
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\Z", re.ASCII)
_MAX_TOKENS = 150_000


class UnsupportedStream(ValueError):
    """A conservative pass-through. Do not accept partial lexer results."""


@dataclass(frozen=True, slots=True)
class _Token:
    value: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class TextSite:
    start: int
    end: int
    angled: bool
    replacement: bytes = b" "
    # Only offsets. The operand itself may contain a name or ID.
    operand: tuple = ()
    block: int = -1


def _literal_end(s, pos):
    depth = 1
    while match := _SPECIAL.search(s, pos):
        ch = match[0]
        pos = match.end()
        if ch == "\\":
            pos += 1
            continue
        depth += 1 if ch == "(" else -1
        if not depth:
            return pos
    raise UnsupportedStream


def _tokens(s):
    pos, stack, output = 0, [], []
    while pos < len(s):
        if len(output) >= _MAX_TOKENS or len(stack) > 64:
            raise UnsupportedStream
        skip = _SPACE.match(s, pos)
        if skip:
            pos = skip.end()
            continue
        start = pos
        ch = s[pos]
        if ch == "(":
            pos, token = _literal_end(s, pos + 1), "()"
        elif ch == "<" and not s.startswith("<<", pos):
            pos = s.find(">", pos + 1) + 1
            if not pos or not re.fullmatch(r"[a-fA-F0-9\x00\t\n\f\r ]*", s[start+1:pos-1]):
                raise UnsupportedStream
            token = "()"
        elif ch == "[" or s.startswith("<<", pos):
            stack.append(("]" if ch == "[" else ">>", pos))
            pos += 1 if ch == "[" else 2
            continue
        elif ch == "]" or s.startswith(">>", pos):
            if not stack:
                raise UnsupportedStream
            close, start = stack.pop()
            if not s.startswith(close, pos):
                raise UnsupportedStream
            pos += len(close)
            token = "[]" if close == "]" else "<<>>"
        else:
            word = _WORD.match(s, pos)
            if not word:
                raise UnsupportedStream
            pos, token = word.end(), word[0]
            if token.startswith("/") and "#" in token:
                token = re.sub(r"#([\da-fA-F]{2})", lambda m: chr(int(m[1], 16)), token)
            if token == "BI" or token in ("/ActualText", "/Alt", "/OC"):
                # Inline image data has no reliable text delimiter. Optional and
                # alternate text could change without a corresponding paint.
                raise UnsupportedStream
        if not stack:
            output.append(_Token(token, start, pos))
    if stack:
        raise UnsupportedStream
    return output


def _segments(s, opening, closing):
    result, stack = [], []
    try:
        for token in _tokens(s):
            if token.value == opening:
                stack.append(token.start)
            elif token.value == closing and stack:
                start = stack.pop()
                if not stack:
                    result.append((start, token.end, s[start:token.end]))
    except UnsupportedStream:
        return []
    return result


def parse_qq_blocks(s):
    """cp40: retain the legacy outer q…Q ranges for inspection only."""
    return _segments(s, "q", "Q")


def parse_bt_et_segments(s):
    return _segments(s, "BT", "ET")


def invoked_forms(data):
    """Only names used by actual Do operators. Ignore strings and unused resources."""
    tokens = _tokens(data.decode("latin-1"))
    return {tokens[i-1].value[1:] for i, t in enumerate(tokens)
            if t.value == "Do" and i and tokens[i-1].value.startswith("/")}


def _angled(tokens, i):
    values = [tok.value for tok in tokens[i-6:i]]
    if len(values) != 6 or not all(_NUMBER.fullmatch(v) for v in values):
        raise UnsupportedStream
    a, b, c, d = map(float, values[:4])
    return bool((b or c) and (a or d))


def text_sites(data, *, invoked=None):
    """Return reversible trials for isolated text operands, never a whole page.

    Preserve font, position, paths, images and graphics state. For a truly
    standalone q matrix cm BT /font size Tf (text) Tj ET Q the entire redundant
    wrapper may be dropped. All other operations outside the show stay put.
    """
    tokens = _tokens(data.decode("latin-1"))
    result, stack = [], []
    cm = tm = False
    inside = False
    block = -1
    for i, tok in enumerate(tokens):
        op = tok.value
        if op == "Do" and invoked is not None:
            if not i or not tokens[i-1].value.startswith("/"):
                raise UnsupportedStream
            invoked.add(tokens[i-1].value[1:])
        elif op == "q":
            stack.append(cm)
        elif op == "Q":
            if not stack:
                raise UnsupportedStream
            cm = stack.pop()
        elif op == "BT":
            if inside:
                raise UnsupportedStream
            inside, tm = True, False
            block = tok.start
        elif op == "ET":
            if not inside:
                raise UnsupportedStream
            inside = False
        elif op == "cm":
            cm = _angled(tokens, i) or cm
        elif op == "Tm":
            tm = _angled(tokens, i)
        elif op == "Tr":
            if i == 0 or tokens[i-1].value not in ("0", "1", "2", "3"):
                raise UnsupportedStream  # clipping text is also a graphics operation
        elif op == "BDC" and (not i or tokens[i-1].value != "<<>>"):
            # A named property list may supply hidden ActualText or /OC.
            raise UnsupportedStream
        elif op in ("'", '"'):
            if not inside or not i or tokens[i-1].value != "()":
                raise UnsupportedStream
            if op == '"' and (i < 3 or not all(_NUMBER.fullmatch(t.value) for t in tokens[i-3:i-1])):
                raise UnsupportedStream
            # Retain the line advance and any word/character spacing.
            result.append(TextSite(tokens[i-1].start, tokens[i-1].end, cm or tm, b"()", block=block))
        elif op in ("Tj", "TJ"):
            operand = "()" if op == "Tj" else "[]"
            if not inside or not i or tokens[i-1].value != operand:
                raise UnsupportedStream
            start, end = tokens[i-1].start, tok.end
            if (i >= 13 and i+2 < len(tokens) and tokens[i-13].value == "q"
                    and tokens[i-6].value == "cm" and tokens[i-5].value == "BT"
                    and tokens[i-4].value.startswith("/") and _NUMBER.fullmatch(tokens[i-3].value)
                    and tokens[i-2].value == "Tf"
                    and tokens[i+1].value == "ET" and tokens[i+2].value == "Q"):
                start, end = tokens[i-13].start, tokens[i+2].end
            result.append(TextSite(start, end, cm or tm, operand=(tokens[i-1].start, tokens[i-1].end),
                                   block=block))
    if inside or stack:
        raise UnsupportedStream
    return result
