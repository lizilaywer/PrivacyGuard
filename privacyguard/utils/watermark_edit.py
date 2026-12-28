# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Remove only provable text or explicit PDF Watermark annotations on a PageEdit copy.

Never edit an existing Contents or Form stream in place. Pages may share both,
including resources reachable through a Form on another page. A deletion must
account exactly for the selected lines while preserving other glyphs and graphics.
"""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import re

import fitz

from .watermark import annotation_refs, classify, inspect_page, page_lines
from .watermark_stream import UnsupportedStream, invoked_forms, text_sites

_MAX_BYTES = 8 * 1024 * 1024
_MAX_TRIALS = 24
_REF = re.compile(r"(\d+)\s+(\d+)\s+R\b")


def _line_key(line):
    # Pinned MuPDF returns identical coordinates for unchanged glyphs.
    return (line["dir"], line["wmode"], tuple(
        (s["font"], s["size"], s["flags"], s["color"], s.get("alpha"),
         s.get("char_flags"), tuple((c["c"], c["origin"], c["bbox"]) for c in s["chars"]))
        for s in line["spans"]))


def _graphics(page):
    # Keep hidden OCR runs along with paths and images. Only painted target
    # text is permitted to change.
    return tuple((kind, box) for kind, box in page.get_bboxlog()
                 if kind not in ("fill-text", "stroke-text"))


def fingerprint(page):
    """Small witness kept only until the serialized candidate is reopened."""
    digest = sha256()
    for item in (page.rotation, tuple(page.rect), _graphics(page), tuple(page.annot_xrefs())):
        digest.update(repr(item).encode())
    for line in page_lines(page, detailed=True):
        digest.update(repr(_line_key(line)).encode())
    return digest.digest()


def _new_stream(doc, data, source=None):
    ref = doc.get_new_xref()
    doc.update_object(ref, doc.xref_object(source) if source else "<<>>")
    doc.update_stream(ref, data)
    return ref


def _dictionary(doc, ref, key):
    kind, value = doc.xref_get_key(ref, key)
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]))
    elif kind != "dict":
        raise UnsupportedStream
    if not value.startswith("<<"):
        raise UnsupportedStream
    return value


def _fork_forms(doc, page, wanted, forms):
    """Clone only paths to editable Forms. Never follow a shared dictionary to write."""
    needed = set(wanted)
    for _ in range(12):
        parents = {parent for ref, _, parent, *_ in forms if ref in needed and parent}
        if parents <= needed:
            break
        needed.update(parents)
    else:
        raise UnsupportedStream
    mapping = {0: page.xref}
    for ref in needed:
        if doc.xref_get_key(ref, "Subtype")[1] != "/Form":
            raise UnsupportedStream
        mapping[ref] = _new_stream(doc, doc.xref_stream(ref), ref)
    private = set()
    for ref, name, parent, *_ in forms:
        if ref not in needed:
            continue
        node = mapping[parent]
        if node not in private:
            resources = _dictionary(doc, node, "Resources")
            objects = _dictionary(doc, node, "Resources/XObject")
            doc.xref_set_key(node, "Resources", resources)
            doc.xref_set_key(node, "Resources/XObject", objects)
            private.add(node)
        if not re.fullmatch(r"[A-Za-z0-9_.+-]+", name):
            raise UnsupportedStream
        key = "Resources/XObject/" + name
        old = doc.xref_get_key(node, key)
        if old not in (("xref", f"{ref} 0 R"), ("xref", f"{mapping[ref]} 0 R")):
            raise UnsupportedStream
        doc.xref_set_key(node, key, f"{mapping[ref]} 0 R")
    return mapping


@dataclass
class _Stream:
    ref: int
    data: bytes
    sites: list

    def patch(self, doc, cut):
        pieces, offset = [], 0
        for site in self.sites:
            if (self.ref, site) in cut:
                pieces.extend((self.data[offset:site.start], site.replacement))
                offset = site.end
        pieces.append(self.data[offset:])
        doc.update_stream(self.ref, b"".join(pieces))


def _streams(doc, page):
    forms = page.get_xobjects()
    if len(forms) > 96:
        raise UnsupportedStream
    # An inherited resource directory can contain forms from unrelated pages.
    # Never inspect or change them solely because they exist in that directory.
    active, queue, visited = [], [0], set()
    pending, size = {}, 0
    while queue:
        ref = queue.pop()
        if ref in visited:
            continue
        visited.add(ref)
        if ref and doc.xref_get_key(ref, "OC")[0] != "null":
            continue
        data = doc.xref_stream(ref) if ref else page.read_contents()
        size += len(data)
        if size > _MAX_BYTES:
            raise UnsupportedStream
        children = [form for form in forms if form[2] == ref]
        if children:
            invoked = invoked_forms(data)
            for form in children:
                if form[1] in invoked:
                    active.append(form)
                    queue.append(form[0])
        if not any(op in data for op in (b"TJ", b"Tj", b"'", b'"')):
            continue
        sites = text_sites(data)
        if sites:
            pending[ref] = _Stream(ref, data, sites)
    direct = pending.pop(0, None)
    if pending:
        refs = _fork_forms(doc, page, pending, active)
        for old, stream in pending.items():
            stream.ref = refs[old]
    if direct:
        direct.ref = _new_stream(doc, direct.data)
        page.set_contents(direct.ref)
        pending[0] = direct
    return list(pending.values())


def _isolate(doc, page, streams, lines, targets, graphics):
    """Try common tilted runs together, bisect mixed runs within a fixed budget.

    A matrix can equally belong to ordinary vertical text or a graph label.
    Nothing is retained unless the exact non-target line sequence survives.
    """
    before = tuple(map(_line_key, lines))
    allowed = Counter(key for i, key in enumerate(before) if i in targets)
    expected = tuple(key for i, key in enumerate(before) if i not in targets)
    accepted = set()
    best = len(before)
    attempts = 0
    sites = [(s.ref, t) for s in streams for t in s.sites]
    if len(sites) > 8192:
        return False

    def trial(group):
        nonlocal best, attempts
        if not group or attempts >= _MAX_TRIALS:
            return False
        attempts += 1
        cut = accepted.union(group)
        for stream in streams:
            stream.patch(doc, cut)
        current = tuple(map(_line_key, page_lines(page, detailed=True)))
        if current == expected:
            return _graphics(page) == graphics
        delta = Counter(before)
        delta.subtract(current)
        if sum(delta[k] for k in allowed) <= len(before) - best:
            # No additional target disappeared. Do not exhaust the trial
            # budget subdividing an entire column of ordinary body text.
            return False
        if len(current) < best and all(0 <= n <= allowed[k] for k, n in delta.items()):
            accepted.update(group)
            best = len(current)
            return False
        if len(group) < 2:
            return False
        mid = len(group) // 2
        return trial(group[:mid]) or trial(group[mid:])

    return trial([pair for pair in sites if pair[1].angled]) or trial(
        [pair for pair in sites if not pair[1].angled])


def remove_text_marks(doc, page, *, manual=False):
    """All selected visible marks on this page or none. Native failures abort the transaction."""
    if page.parent is not doc:
        raise ValueError("页面与文档不符")
    lines = page_lines(page, detailed=True)
    targets = classify(lines, page.rect, manual=manual, rotation=page.rotation)
    if not targets:
        return 0
    graphics = _graphics(page)
    original = {k: doc.xref_get_key(page.xref, k)[1] for k in ("Contents", "Resources")}
    keep = False
    try:
        streams = _streams(doc, page)
        if not streams:
            return 0
        # Check the private graph before trusting a deletion in it.
        if (_graphics(page) != graphics
                or tuple(map(_line_key, page_lines(page, detailed=True))) != tuple(map(_line_key, lines))):
            return 0
        keep = _isolate(doc, page, streams, lines, targets, graphics)
        return len(targets) if keep else 0
    except UnsupportedStream:
        return 0
    finally:
        if not keep:
            for key, value in original.items():
                if doc.xref_get_key(page.xref, key)[1] != value:
                    doc.xref_set_key(page.xref, key, value)


def _remove_annotations(doc, page, refs):
    if not doc.permissions & fitz.PDF_PERM_ANNOTATE or refs != annotation_refs(page):
        return False
    kind, original = doc.xref_get_key(page.xref, "Annots")
    if kind == "xref":
        original = doc.xref_object(int(original.split()[0]))
    if not re.fullmatch(r"\[\s*(?:\d+\s+\d+\s+R\s*)+\]", original):
        return False
    objects = list(_REF.finditer(original))
    if len(objects) != len(page.annot_xrefs()):
        return False
    # Preserve locked objects, reply chains, popups, widgets and other annotations.
    for match in objects:
        ref = int(match[1])
        if ref in refs and any(doc.xref_get_key(ref, k)[0] != "null" for k in ("Popup", "IRT")):
            return False
        for key in ("IRT", "Parent"):
            reply = doc.xref_get_key(ref, key)
            if reply[0] == "xref" and int(reply[1].split()[0]) in refs:
                return False
    kept = [m[0] for m in objects if int(m[1]) not in refs]
    expected = [a for a in page.annot_xrefs() if a[0] not in refs]
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(kept) + "]")
    if page.annot_xrefs() != expected:
        raise ValueError("水印批注与其他批注未能分离")
    return True


def remove_page_marks(doc, page, marks, *, manual=False):
    """A mixed or unsupported page is reported, never silently marked complete."""
    if page.parent is not doc or inspect_page(page, manual=manual) != marks:
        raise ValueError("水印位置已变化")
    count = 0
    if marks.text_count and remove_text_marks(doc, page, manual=manual):
        count += marks.text_count
    if marks.annotation_refs and _remove_annotations(doc, page, marks.annotation_refs):
        count += len(marks.annotation_refs)
    return count
