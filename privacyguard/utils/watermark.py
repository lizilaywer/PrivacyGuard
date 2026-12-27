# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""电子卷宗 PDF 水印识别与去除（v37.7.11 cp40，v40.1.4 自 MainWindow 迁出为纯函数）。

Opening samples a few pages with a text-only device. Editing checks the actual
document again. No OCR, pixmap, page rewrite, or user text in notifications.
"""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import math
import re
import unicodedata
import zlib

import fitz

from .watermark_stream import parse_bt_et_segments, parse_qq_blocks

__all__ = ["detect_watermark_spans", "parse_qq_blocks", "parse_bt_et_segments", "remove_watermark_from_stream"]

# A single desktop event handles one page. These are extra guards for expensive pages.
PROBE_BUDGET_MS = 32
_MAX_STREAM_BYTES = 48 * 1024
_MAX_CONTENTS = 192
_TEXT_FLAGS = fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_IGNORE_ACTUALTEXT
_NUMBER = r"[0-9]{15,20}"
_NAME = r"[\u3400-\u9fff·]{2,8}"
_LAWYER = re.compile(
    rf"(?:(?:律师)?(?:执业)?证(?:书)?号[：:]?)?(?:{_NUMBER}[-_·/]*{_NAME}|{_NAME}[-_·/]*{_NUMBER})"
    rf"|(?:律师)?[0-9]{{8,20}}[-_·/]*{_NAME}律师"
)
_WORDS = frozenset((
    "水印", "测试水印", "样本", "样张", "草稿", "机密", "秘密", "绝密", "保密", "内部",
    "内部文件", "内部使用", "内部资料", "内部专用", "严禁外传", "禁止外传", "禁止复印",
    "禁止复制", "不得外传", "仅供参考", "仅供内部使用", "仅供查阅", "仅供阅卷",
    "DRAFT", "CONFIDENTIAL", "STRICTLYCONFIDENTIAL", "DONOTCOPY", "SAMPLE", "WATERMARK",
    "TOPSECRET", "FORINTERNALUSEONLY", "INTERNALUSEONLY", "NOTFORSALE", "COPY",
))


@dataclass(frozen=True)
class PageMarks:
    """Only non-personal evidence is retained across pages or a confirmation."""
    text_count: int = 0
    annotation_refs: tuple = ()
    text_proof: bytes = b""

    @property
    def count(self):
        return self.text_count + len(self.annotation_refs)


def sample_pages(total):
    """Include the first page after a cover, the middle and the end of a long volume."""
    if total <= 6:
        return tuple(range(max(0, total)))
    return tuple(dict.fromkeys((0, 1, total // 2, total - 1, total // 4, 3 * total // 4)))


def _cheap_page(page):
    refs = page.get_contents()
    if not refs or len(refs) > _MAX_CONTENTS:
        return False
    # A scan commonly contains only a small Do instruction and a large bitmap.
    # Inspect the resource table, never read or decode the bitmap itself.
    if not page.get_fonts():
        return False
    forms = page.get_xobjects()
    if len(forms) > 16:
        return False
    doc = page.parent
    size = 0
    for ref in [*refs, *dict.fromkeys(form[0] for form in forms)]:
        kind, length = doc.xref_get_key(ref, "Length")
        if kind != "int" or not length.isdecimal():
            return False
        remaining = _MAX_STREAM_BYTES - size
        if int(length) > remaining:
            return False
        # A kilobyte of compressed repeated text may expand into hundreds of
        # thousands of glyphs. Limit expansion before handing the page to MuPDF.
        kind, filters = doc.xref_get_key(ref, "Filter")
        if kind == "null":
            size += int(length)
        elif filters in ("/FlateDecode", "[/FlateDecode]", "/Fl", "[/Fl]"):
            try:
                reader = zlib.decompressobj()
                size += len(reader.decompress(doc.xref_stream_raw(ref), remaining + 1))
                if not reader.eof or size > _MAX_STREAM_BYTES:
                    return False
            except zlib.error:
                return False
        else:
            return False
    return True


def page_lines(page, *, detailed=False):
    """Use displayed coordinates even on /Rotate pages without changing page.rotation.

    Exclude annotations (handled separately), images and alternate ActualText.
    Retain the full line for stamps extending beyond a page edge.
    """
    # PyMuPDF 1.27.1 get_textpage() temporarily writes /Rotate, even on a
    # read-only probe. Run the same text device on page contents only. A display
    # list clipped to the paper loses the ends of tilted credential numbers.
    mu = fitz.mupdf
    native = mu.FzStextPage(mu.FzRect(*fitz.INFINITE_RECT()))
    options = mu.FzStextOptions()
    options.flags = _TEXT_FLAGS
    device = mu.fz_new_stext_device(native, options)
    try:
        source = page.this
        if isinstance(source, mu.PdfPage):
            source = source.super()
        mu.fz_run_page_contents(source, device, mu.FzMatrix(), mu.FzCookie())
    finally:
        mu.fz_close_device(device)
    textpage = fitz.TextPage(native)
    data = textpage.extractRAWDICT() if detailed else textpage.extractDICT()
    return [line for block in data["blocks"] if block["type"] == 0 for line in block["lines"]]


def _visible_spans(line):
    spans = line["spans"]
    if not spans or any(s.get("alpha", 255) < 12 or not (s.get("char_flags", 16) & 48) for s in spans):
        return None
    return spans


def _key(text):
    return "".join(unicodedata.normalize("NFKC", text).upper().split())


def _span_text(span):
    return span["text"] if "text" in span else "".join(c["c"] for c in span["chars"])


def _rgb(span):
    color = span.get("color", 0)
    return color >> 16 & 255, color >> 8 & 255, color & 255


def _light(span):
    rgb = _rgb(span)
    return span.get("alpha", 255) <= 135 or (min(rgb) >= 145 and max(rgb) < 250)


def _stamp_ink(span):
    """Do not mistake solid colored seal text or white captions for a background."""
    rgb = _rgb(span)
    return span.get("alpha", 255) > 170 and (max(rgb) - min(rgb) > 55 or min(rgb) >= 250)


def _tiled(points, rect):
    """Require a grid or a repeated background, never just a header on several pages."""
    if len(points) < 3:
        return False
    xs, ys = zip(*points)
    return max(xs) - min(xs) > rect.width * .18 and max(ys) - min(ys) > rect.height * .18


def classify(lines, rect, *, manual=False, rotation=0):
    """Map exact line indices to a reason. Digits, color and font alone prove nothing."""
    found, repeats = {}, defaultdict(dict)
    anchors, edges = defaultdict(set), []
    for i, line in enumerate(lines):
        dx, dy = line["dir"]
        # Never confuse a 90° caption or slight page skew with a diagonal stamp.
        diagonal = min(abs(dx), abs(dy)) >= .20
        horizontal = abs(dy) < .02 or (rotation % 180 == 90 and abs(dx) < .02)
        box = fitz.Rect(line["bbox"])
        if not box.intersects(rect):
            continue
        spans = _visible_spans(line)
        if not spans or min(s["size"] for s in spans) < 10:
            continue
        size = max(s["size"] for s in spans)
        if not math.isfinite(size) or (not diagonal and size < 30):
            continue
        text = _key("".join(map(_span_text, spans)))
        if not text or len(text) > 80 or "\ufffd" in text:
            continue
        mid = (box.tl + box.br) * .5
        light = all(_light(s) for s in spans)
        distance = max(abs(mid.x / rect.width - .5), abs(mid.y / rect.height - .5))
        style = (round(dx, 2), round(dy, 2), round(size, 1),
                 spans[0].get("color"), spans[0].get("alpha"), spans[0].get("font"))
        if any(_stamp_ink(s) for s in spans):
            continue
        if diagonal and _LAWYER.fullmatch(text):
            found[i] = "credential"
            anchors[style].add(text)
        elif text in _WORDS or re.fullmatch(r"仅供.{2,20}(?:使用|查阅|阅卷|参考)", text):
            # Opaque words also occur in charts and seals. Only consider them
            # if large, diagonal and in the main body of the page.
            if ((diagonal and (light or (size >= 30 and distance <= 1/3))) or
                    (horizontal and distance <= .22 and light and size >= 30)):
                found[i] = "label"
        elif diagonal and manual and text == "WM" and size >= 22:
            # Ambiguous abbreviations require the manual cp40 action.
            found[i] = "label"
        elif diagonal:
            if (len(text) >= 3 and
                    (box.x0 <= 3 or box.y0 <= 3 or box.x1 >= rect.width-3 or box.y1 >= rect.height-3)):
                edges.append((i, style, text))
            if (light and size >= 14 and len(text) >= 4 and not text.isdecimal()
                    and not any(ch in text for ch in "。；，！？")):
                repeats[style, text].setdefault((round(mid.x), round(mid.y)), []).append(i)
    for i, style, text in edges:
        if any(key.startswith(text) or key.endswith(text) for key in anchors.get(style, ())):
            found[i] = "credential"
    for points in repeats.values():
        if _tiled(points, rect):
            for indices in points.values():
                for i in indices:
                    found.setdefault(i, "tiled")
    return found


def detect_watermark_spans(page, *, manual=True):
    """One entry per visible mark. Duplicate overprints are still verified at edit time."""
    lines = page_lines(page)
    seen, result = set(), []
    for i, kind in classify(lines, page.rect, manual=manual, rotation=page.rotation).items():
        line = lines[i]
        text = "".join(map(_span_text, line["spans"])).strip()
        key = tuple(round(v, 1) for v in line["bbox"]), text
        if key not in seen:
            seen.add(key)
            result.append({"bbox": line["bbox"], "text": text, "kind": kind})
    return result


def annotation_refs(page):
    """Only explicit, visible /Watermark annotations. Never treat a stamp as one."""
    doc = page.parent
    result = []
    for ref, kind, *_ in page.annot_xrefs():
        if kind != fitz.PDF_ANNOT_WATERMARK:
            continue
        key, flags = doc.xref_get_key(ref, "F")
        # Invisible, hidden, no-view, read-only or locked.
        if key not in ("int", "null") or (key == "int" and int(flags) & (1 | 2 | 32 | 64 | 128 | 512)):
            continue
        if doc.xref_get_key(ref, "AP/N")[0] != "xref" or doc.xref_get_key(ref, "OC")[0] != "null":
            continue
        annotation = page.load_annot(ref)
        if (annotation is None or annotation.opacity == 0
                or not (annotation.rect * page.rotation_matrix).intersects(page.rect)):
            continue
        result.append(ref)
    return tuple(result)


def inspect_page(page, *, quick=False, manual=False):
    annotations = annotation_refs(page)
    if quick and (annotations or not _cheap_page(page)):
        return PageMarks(annotation_refs=annotations)
    marks = detect_watermark_spans(page, manual=manual)
    # Bind a confirmation to the exact text, location and evidence on the
    # staged copy. Keep no extracted strings in the document-wide result.
    proof = sha256(repr(marks).encode()).digest() if marks and not quick else b""
    return PageMarks(len(marks), annotations, proof)


def remove_watermark_from_stream(doc, page):
    """cp40 compatibility entry. Edit verified text only, never flatten annotations."""
    from .watermark_edit import remove_text_marks
    return remove_text_marks(doc, page, manual=True)
