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
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import groupby
import marshal
import re

import fitz

from .watermark import _span_text, annotation_refs, page_lines, plan_text
from .pdf_paint import paint_log
from .watermark_stream import UnsupportedStream, invoked_forms, text_sites
from .watermark_tiles import PROTECTED_RUNS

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
    return tuple((kind, box) for kind, box in paint_log(page, annotations=True)
                 if kind not in ("fill-text", "stroke-text"))


def fingerprint(page):
    """Small witness kept only until the serialized candidate is reopened."""
    digest = sha256()
    for item in (page.rotation, tuple(page.rect), _graphics(page), tuple(page.annot_xrefs())):
        digest.update(repr(item).encode())
    for line in page_lines(page, detailed=True):
        # A version-2 primitive tuple has no reference table or object IDs.
        # Only encode our own data, never deserialize anything from the PDF.
        digest.update(marshal.dumps(_line_key(line), 2))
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
    sources: tuple

    def replaced(self, doc, cut):
        """Identify only replaced source streams, not shared, untouched backgrounds."""
        removed = [s for s in self.sites if (self.ref, s) in cut]
        if not removed:
            return ()
        if len(self.sources) == 1:
            return self.sources
        # page.read_contents() joins /Contents elements with a space. Prove
        # the offsets before using them, including operands split across streams.
        old, start, index = [], 0, 0
        for ref in self.sources:
            raw = doc.xref_stream(ref)
            if not self.data.startswith(raw, start):
                raise UnsupportedStream
            end = start + len(raw)
            while index < len(removed) and removed[index].end <= start:
                index += 1
            if index < len(removed) and removed[index].start < end:
                old.append(ref)
            start = end + 1
        if start != len(self.data) + 1:
            raise UnsupportedStream
        return old

    def patched(self, cut):
        pieces, offset = [], 0
        for site in self.sites:
            if (self.ref, site) in cut:
                pieces.extend((self.data[offset:site.start], site.replacement))
                offset = site.end
        pieces.append(self.data[offset:])
        return b"".join(pieces)

    def patch(self, doc, cut):
        doc.update_stream(self.ref, self.patched(cut))


def _check_form_paths(doc, page, invoked, size):
    """Exclude unused and optional subtrees on pages with credential stamps.

    An unused Form or one on a disabled layer may contain a second copy.
    Neither a bounding box check nor pruning dead xrefs can rule it out.
    """
    forms = page.get_xobjects()
    if len(forms) > 96:
        raise UnsupportedStream
    children = defaultdict(list)
    for ref, name, parent, *_ in forms:
        children[parent].append((name, ref))
    seen, queue = {0}, [(0, invoked)]
    while queue:
        parent, names = queue.pop()
        for name, ref in children[parent]:
            if name not in names:
                raise UnsupportedStream
            if ref in seen:
                continue
            seen.add(ref)
            if doc.xref_get_key(ref, "OC")[0] != "null":
                raise UnsupportedStream
            data = doc.xref_stream(ref)
            size += len(data)
            if size > _MAX_BYTES:
                raise UnsupportedStream
            if ref in children or b"BDC" in data:
                nested = set()
                text_sites(data, invoked=nested)
                queue.append((ref, nested))
    if set(children) - seen:
        raise UnsupportedStream


def _streams(doc, page, *, credentials=False):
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
            if credentials:
                raise UnsupportedStream
            continue
        data = doc.xref_stream(ref) if ref else page.read_contents()
        size += len(data)
        if size > _MAX_BYTES:
            raise UnsupportedStream
        children = [form for form in forms if form[2] == ref]
        shows = any(op in data for op in (b"TJ", b"Tj", b"'", b'"'))
        if shows or (credentials and b"BDC" in data):
            invoked = set()
            sites = text_sites(data, invoked=invoked)
        else:
            sites = []
            invoked = invoked_forms(data) if children else set()
        for form in children:
            if form[1] in invoked:
                active.append(form)
                queue.append(form[0])
            elif credentials:
                raise UnsupportedStream
        if sites:
            sources = (ref,) if ref else tuple(page.get_contents())
            pending[ref] = _Stream(ref, data, sites, sources)
    if credentials and len(active) != len(forms):
        raise UnsupportedStream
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


def _isolate(doc, page, streams, lines, targets, graphics, retired=None):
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
            if _graphics(page) != graphics:
                return False
            if retired is not None:
                for stream in streams:
                    retired.update(stream.replaced(doc, cut))
            return True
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


def _tile_runs(data, sites, count, layer_counts=()):
    """One show or one repeated, identical sequence per BT…ET.

    A writer may set the name, brackets and digits in different fonts.
    Never gather individual parts just because their frequencies agree.
    The resulting trial must still match the approved glyphs exactly.
    """
    groups, individual = defaultdict(list), defaultdict(list)
    for _, block in groupby(sites, key=lambda s: s.block):
        run = list(block)
        for s in run:
            if s.angled and s.operand:
                individual[data[slice(*s.operand)]].append(s)
        if all(site.angled and site.operand for site in run):
            signature = tuple(data[slice(*site.operand)] for site in run)
            groups[signature].append(run)
    if len(layer_counts) > 1:
        # Several impressions can share one stream. Require *all* repeated
        # whole blocks to account for all approved strings. Never pick a
        # subset of equal-frequency captions or mix pieces from two labels.
        repeated = [blocks for blocks in groups.values() if len(blocks) > 1]
        if sorted(map(len, repeated)) != layer_counts:
            return []
        return [sorted((s for blocks in repeated for run in blocks for s in run),
                       key=lambda site: site.start)]
    # A different writer may position the whole sheet in one BT with
    # multiple Tm operators. Preserve the original one-operand path there.
    sequences = [[site for block in blocks for site in block]
                 for signature, blocks in groups.items() if len(signature) > 1 and len(blocks) == count]
    return sequences or [run for run in individual.values() if len(run) == count]


def _remove_tiles(doc, page, lines, targets, graphics, retired, *, extended, overlay):
    """Try one exact, repeated show operand on the page, leaving Forms alone.

    A matching count is only a way to select a trial. Validate all glyphs,
    including invisible OCR, off-sheet text and unrelated angled captions.
    """
    data = page.read_contents()
    if len(data) > _MAX_BYTES or not _MAX_TRIALS:
        raise UnsupportedStream
    invoked = set()
    sites = text_sites(data, invoked=invoked)
    if len(sites) > 8192:
        raise UnsupportedStream
    counts = ()
    if overlay:
        labels = Counter("".join(map(_span_text, lines[i]["spans"])) for i in targets)
        counts = sorted(labels.values())
    runs = _tile_runs(data, sites, len(targets), counts)
    expected = tuple(_line_key(line) for i, line in enumerate(lines) if i not in targets)

    def verified():
        return (tuple(map(_line_key, page_lines(page, detailed=True))) == expected
                and _graphics(page) == graphics)

    if len(runs) == 1 or (overlay and 1 < len(runs) <= min(4, _MAX_TRIALS)):
        _check_form_paths(doc, page, invoked, len(data))
        # A table field and a real overlay can repeat equally often. Try
        # complete independent runs against the original, never combinations.
        # Commit only the one preserving every non-target glyph and drawing.
        sources = tuple(page.get_contents())
        for sites in runs:
            stream = _Stream(0, data, sites, sources)
            cut = {(0, site) for site in sites}
            page.set_contents(_new_stream(doc, stream.patched(cut)))
            if verified():
                break
        else:
            return False
    elif extended and not runs and invoked and not any(s.angled for s in sites):
        # A merge can wrap an entire stamped page in a Form. Keep the same
        # one-stream requirement and prove the private graph before editing.
        streams = _streams(doc, page, credentials=True)
        candidates = [(s, run) for s in streams for run in _tile_runs(s.data, s.sites, len(targets), counts)]
        if overlay and not candidates:
            # A single plain Form can be stamped repeatedly through angled
            # Do matrices. Only try a unique private, single-show Form. Verify
            # the precise number, positions and style of all disappearing lines.
            candidates = [(s, s.sites) for s in streams if s.ref not in page.get_contents()
                          and len(s.sites) == 1 and s.sites[0].operand]
        if (len(candidates) != 1 or _graphics(page) != graphics
                or tuple(map(_line_key, page_lines(page, detailed=True))) != tuple(map(_line_key, lines))):
            raise UnsupportedStream
        stream, run = candidates[0]
        cut = {(stream.ref, site) for site in run}
        stream.patch(doc, cut)
        if not verified():
            return False
    else:
        return False
    if retired is not None:
        retired.update(stream.replaced(doc, cut))
    return True


def _apply_text(doc, page, lines, targets, retired=None):
    credentials = not PROTECTED_RUNS.isdisjoint(targets.values())
    overlay = "overlay" in targets.values()
    extended = "extension" in targets.values() or "pattern" in targets.values() or overlay
    graphics = _graphics(page)
    original = {k: doc.xref_get_key(page.xref, k)[1] for k in ("Contents", "Resources")}
    keep = False
    try:
        tiles = {i for i, kind in targets.items() if kind in PROTECTED_RUNS or kind == "extension"}
        if len(tiles) >= 4 or overlay:
            if _remove_tiles(doc, page, lines, tiles, graphics, retired, extended=extended, overlay=overlay):
                if len(tiles) == len(targets):
                    keep = True
                else:
                    # A separate caption or label is still subject to the
                    # normal isolation proof. Roll both edits back on failure.
                    remaining = [i for i in range(len(lines)) if i not in tiles]
                    rest = {n: targets[i] for n, i in enumerate(remaining) if i in targets}
                    keep = _apply_text(doc, page, [lines[i] for i in remaining], rest, retired)
                return keep
            if extended:
                return False
            if doc.xref_get_key(page.xref, "Contents")[1] != original["Contents"]:
                doc.xref_set_key(page.xref, "Contents", original["Contents"])
        streams = _streams(doc, page, credentials=credentials)
        if not streams:
            return 0
        # Check the private graph before trusting a deletion in it.
        if (_graphics(page) != graphics
                or tuple(map(_line_key, page_lines(page, detailed=True))) != tuple(map(_line_key, lines))):
            return 0
        keep = _isolate(doc, page, streams, lines, targets, graphics, retired if credentials else None)
        return keep
    except UnsupportedStream:
        return 0
    finally:
        if not keep:
            for key, value in original.items():
                if doc.xref_get_key(page.xref, key)[1] != value:
                    doc.xref_set_key(page.xref, key, value)


def remove_text_marks(doc, page, *, manual=False):
    """All selected visible marks on this page or none. Native failures abort the transaction."""
    if page.parent is not doc:
        raise ValueError("页面与文档不符")
    lines = page_lines(page, detailed=True)
    marks, targets = plan_text(page, lines, manual=manual)
    if marks.uncertain or not targets or not _apply_text(doc, page, lines, targets):
        return 0
    return marks.text_count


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


def remove_page_marks(doc, page, marks, *, manual=False, retired=None):
    """A mixed or unsupported page is reported, never silently marked complete."""
    if page.parent is not doc:
        raise ValueError("水印位置已变化")
    lines = page_lines(page, detailed=True)
    checked, targets = plan_text(page, lines, annotation_refs(page), manual=manual)
    if checked != marks:
        raise ValueError("水印位置已变化")
    if marks.uncertain:
        return 0
    count = 0
    replaced = set() if retired is not None else None
    if marks.text_count and _apply_text(doc, page, lines, targets, replaced):
        count += marks.text_count
        if retired is not None:
            retired.update(replaced)
    if marks.annotation_refs and _remove_annotations(doc, page, marks.annotation_refs):
        count += len(marks.annotation_refs)
    return count
