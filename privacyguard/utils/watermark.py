# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""电子卷宗 PDF 水印识别与去除（v37.7.11 cp40，v40.1.4 自 MainWindow 迁出为纯函数）。

Opening samples a few pages without pixels. Full checks can inspect compact
table rules on scans. No OCR, page rewrite, or user text in notifications.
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
from . import watermark_overlay, watermark_tiles

__all__ = ["detect_watermark_spans", "parse_qq_blocks", "parse_bt_et_segments", "remove_watermark_from_stream"]

# A single desktop event handles one page. These are extra guards for expensive pages.
PROBE_BUDGET_MS = 32
_MAX_STREAM_BYTES = 24 * 1024
_MAX_CONTENTS = 192
_MAX_PROBE_ANNOTATIONS = 64
_TEXT_FLAGS = fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_IGNORE_ACTUALTEXT
# A long number next to a field name is common in financial/legal tables.
# Require a short name and a 17-digit number unless explicitly labelled.
_NAME = r"[\u3400-\u9fff]{2,4}"
_LAWYER = re.compile(
    rf"(?:[0-9]{{17}}[-_·/]*{_NAME}|{_NAME}[-_·/]*[0-9]{{17}})"
    rf"|(?:律师执业|律师|执业)证(?:书)?号:?[0-9]{{15,20}}[-_·/]*{_NAME}(?:律师)?"
    rf"|(?:律师)?[0-9]{{8,20}}[-_·/]*{_NAME}律师"
)
_FIELD = re.compile(
    r"银行|账号|帐号|账户|帐户|编号|合同|统一|代码|号码|卡号|单号|案号|文号|流水|金额|"
    r"交易|开户|身份|证件|税号|票号|日期|电话|手机|联系|证号|单据|收款|付款|签字|签名|"
    r"姓名|客户|地址|公章|盖章|申请|经办|签发|工作单位|所属单位|用人单位|"
    r"借据|借条|贷款|发票|订单|合计|收据|凭证|清单|账单|帐单|欠条|回单|"
    r"保单|判决|信用卡|证据|营业执照|原告|被告|裁定|诉状|案件|收条|公证|银行卡|"
    r"档案|卷宗|索引|登记|备案|凭单|项目|受理|受托|清册|序号|批次"
)
_ORGANIZATION = re.compile(r"[\u3400-\u9fffA-Z]{2,28}(?:公司|律师事务所|法院|机构|单位)")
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
    uncertain: bool = False

    @property
    def count(self):
        return self.text_count + len(self.annotation_refs)


def sample_pages(total):
    """Include the first page after a cover, the middle and the end of a long volume."""
    if total <= 6:
        return tuple(range(max(0, total)))
    return tuple(dict.fromkeys((0, 1, total // 2, total - 1, total // 4, 3 * total // 4)))


def _fits_form_budget(forms, streams):
    """Bound repeated and nested placements as well as the unique stream bytes.

    A small page can paint a Form hundreds of times. For the quick probe use
    the costliest child for each possible Do. Overestimation just skips a page.
    """
    children = defaultdict(set)
    for ref, _, parent, *_ in forms:
        children[parent].add(ref)
    costs = {}

    def cost(ref, path):
        if ref in path:
            return _MAX_STREAM_BYTES + 1
        if ref not in costs:
            data = streams[ref]
            total = len(data)
            if children[ref]:
                largest = max(cost(child, path | {ref}) for child in children[ref])
                total += data.count(b"Do") * max(512, largest)
            costs[ref] = total
        return costs[ref]

    return cost(0, set()) <= _MAX_STREAM_BYTES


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
    streams = defaultdict(bytearray)
    for index, ref in enumerate([*refs, *dict.fromkeys(form[0] for form in forms)]):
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
            if not forms:
                size += int(length)
                continue
            data = doc.xref_stream_raw(ref)
        elif filters in ("/FlateDecode", "[/FlateDecode]", "/Fl", "[/Fl]"):
            try:
                reader = zlib.decompressobj()
                data = reader.decompress(doc.xref_stream_raw(ref), remaining + 1)
                if not reader.eof:
                    return False
            except zlib.error:
                return False
        else:
            return False
        size += len(data)
        if size > _MAX_STREAM_BYTES:
            return False
        if forms:
            streams[0 if index < len(refs) else ref].extend(data)
    return not forms or _fits_form_budget(forms, streams)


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


def _stamp_ink(span, *, wide_label):
    """Protect seal ink, including translucent red, and white captions."""
    rgb = _rgb(span)
    if min(rgb) >= 250:
        return True
    if max(rgb) - min(rgb) <= 55:
        return False
    # A very pale, page-spanning blue notice is also common in e-documents.
    return not (wide_label and rgb[2] > rgb[0] and span.get("alpha", 255) <= 90)


def _tiled(points, rect):
    """Require a grid or a repeated background, never just a header on several pages."""
    if len(points) < 3:
        return False
    xs, ys = zip(*points)
    return max(xs) - min(xs) > rect.width * .18 and max(ys) - min(ys) > rect.height * .18


def classify(lines, rect, *, manual=False, rotation=0):
    """Map exact line indices to a reason. Digits, color and font alone prove nothing."""
    found, repeats = {}, defaultdict(dict)
    styles, ordinary = {}, set()
    small_dark = defaultdict(list)
    patterns = defaultdict(list)
    # An inserted page can be scaled to A4 or smaller. Only a proven
    # full-sheet overlay may use the smaller, page-relative threshold.
    overlay_min = max(7., min(14., min(rect.width, rect.height) * .012))
    for i, line in enumerate(lines):
        dx, dy = line["dir"]
        # Never confuse a 90° caption or slight page skew with a diagonal stamp.
        diagonal = min(abs(dx), abs(dy)) >= .34
        horizontal = abs(dy) < .02 or (rotation % 180 == 90 and abs(dx) < .02)
        box = fitz.Rect(line["bbox"])
        if not box.intersects(rect):
            continue
        spans = _visible_spans(line)
        if not spans:
            continue
        smallest = min(s["size"] for s in spans)
        size = max(s["size"] for s in spans)
        small = smallest < 10 or size < 14
        if (not math.isfinite(size) or (not diagonal and (small or size < 30))
                or (small and (smallest < 6 or size < overlay_min))):
            continue
        text = _key("".join(map(_span_text, spans)))
        if not text or len(text) > 80 or "\ufffd" in text:
            continue
        mid = (box.tl + box.br) * .5
        light = all(_light(s) for s in spans)
        distance = max(abs(mid.x / rect.width - .5), abs(mid.y / rect.height - .5))
        style = (round(dx, 2), round(dy, 2), round(size, 1),
                 spans[0].get("color"), spans[0].get("alpha"), spans[0].get("font"))
        field = _FIELD.search(re.sub(r"^(?:律师执业|律师|执业)证(?:书)?号:?", "", text))
        label = text in _WORDS or re.fullmatch(r"仅供.{2,20}(?:使用|查阅|阅卷|参考)", text)
        wide = bool(label and diagonal and len(text) >= 5 and size >= 40
                    and max(box.width, box.height) >= min(rect.width, rect.height) * .5)
        if any(_stamp_ink(s, wide_label=wide) for s in spans):
            continue
        styles[i] = style
        profile = None
        if not small and diagonal and size >= 16 and not field and _LAWYER.fullmatch(text):
            found[i] = "credential"
            if size < 19 and not light and "律师" not in text and "执业" not in text:
                small_dark[style, text].append((i, (round(mid.x), round(mid.y))))
            continue
        if diagonal and light:
            profile = watermark_tiles.candidate(text, spans, _FIELD)
            if profile:
                if small:
                    profile = "background"
                patterns[profile, style, text].append(i)
        if small:
            continue
        if label and not field and (
                (diagonal and size >= 24 and distance <= 1/3 and (light or size >= 30))
                or (horizontal and distance <= .22 and size >= 30 and
                    all(s.get("alpha", 255) <= 135 for s in spans))):
            found[i] = "label"
        elif (diagonal and manual and text == "WM" and size >= 22 and distance <= .25
              and size >= min(rect.width, rect.height) * .075):
            # Ambiguous abbreviations require the manual cp40 action.
            found[i] = "label"
        elif (diagonal and text.isdecimal() and len(text) >= 6 and
              (box.x0 <= 3 or box.y0 <= 3 or box.x1 >= rect.width-3 or box.y1 >= rect.height-3)):
            # The text device already returns full strings at the page edge.
            # An independent number is never authorized by a matching prefix.
            continue
        elif diagonal and light and not field and (label or _ORGANIZATION.fullmatch(text)):
            repeats[style, text].setdefault((round(mid.x), round(mid.y)), []).append(i)
        elif not profile:
            ordinary.add(style)
    for entries in small_dark.values():
        if not _tiled({pos for _, pos in entries}, rect):
            for i, _ in entries:
                found.pop(i)
    for points in repeats.values():
        if _tiled(points, rect):
            for indices in points.values():
                for i in indices:
                    found.setdefault(i, "tiled")
    if patterns:
        proven = watermark_tiles.patterns(lines, rect, patterns, _span_text)
        for (profile, style, text), indices in patterns.items():
            if indices[0] in proven:
                found.update(dict.fromkeys(indices, "pattern"))
            elif (profile == "identity" and len(indices) == 1
                  and watermark_tiles.central_identity(lines[indices[0]], rect, text)):
                found[indices[0]] = "credential"
            elif (style, text) not in repeats and not any(i in found for i in indices):
                ordinary.add(style)
    # A matching label among ordinary captions of the same font, size, angle
    # and ink can be a table heading. Keep the whole ambiguous style intact.
    return {i: kind for i, kind in found.items() if styles[i] not in ordinary}


def _page_targets(page, lines, manual, *, quick=False):
    targets = classify(lines, page.rect, manual=manual, rotation=page.rotation)
    return watermark_overlay.select(
        page, lines, targets, span_text=_span_text, key=_key, visible=_visible_spans,
        light=_light, stamp_ink=_stamp_ink, field=_FIELD, quick=quick)


def detect_watermark_spans(page, *, manual=True, quick=False):
    """One entry per visible mark. Duplicate overprints are still verified at edit time."""
    lines = page_lines(page)
    return _visible_marks(lines, _page_targets(page, lines, manual, quick=quick))


def _visible_marks(lines, targets):
    seen, result = set(), []
    for i, kind in targets.items():
        line = lines[i]
        text = "".join(map(_span_text, line["spans"])).strip()
        key = tuple(round(v, 1) for v in line["bbox"]), text
        if key not in seen:
            seen.add(key)
            result.append({"bbox": line["bbox"], "text": text, "kind": kind})
    return result


def annotation_refs(page, *, quick=False):
    """Only explicit, visible /Watermark annotations. Never treat a stamp as one."""
    doc = page.parent
    result = []
    refs = page.annot_xrefs()
    if quick and len(refs) > _MAX_PROBE_ANNOTATIONS:
        return ()
    for ref, kind, *_ in refs:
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
    annotations = annotation_refs(page, quick=quick)
    if quick and (annotations or not _cheap_page(page)):
        return PageMarks(annotation_refs=annotations)
    if quick:
        return PageMarks(len(detect_watermark_spans(page, manual=manual, quick=True)), annotations)
    return plan_text(page, page_lines(page), annotations, manual=manual)[0]


def plan_text(page, lines, annotations=(), *, manual=False):
    """Bind approval to visible and off-sheet copies, including overprints."""
    rect = page.rect
    targets = _page_targets(page, lines, manual)
    count = len(_visible_marks(lines, targets))
    extra, uncertain = watermark_tiles.extend(
        lines, rect, targets, credential=_LAWYER, field=_FIELD, key=_key, span_text=_span_text,
        visible=_visible_spans, light=_light)
    targets.update(dict.fromkeys(extra, "extension"))
    proof = b""
    if targets:
        evidence = [(targets[i], lines[i]["bbox"], watermark_tiles.appearance(lines[i], _span_text),
                     tuple(s["origin"] for s in lines[i]["spans"])) for i in sorted(targets)]
        proof = sha256(repr(evidence).encode()).digest()
    return PageMarks(count, annotations, proof, uncertain), targets


def remove_watermark_from_stream(doc, page):
    """cp40 compatibility entry. Edit verified text only, never flatten annotations."""
    from .watermark_edit import remove_text_marks
    return remove_text_marks(doc, page, manual=True)
