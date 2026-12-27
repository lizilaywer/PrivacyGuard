# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Bounded second look at dense, sideways print with unreliable row detection."""

from collections import Counter
from statistics import median

import numpy as np

from .base import OCRResult
from .scan_orientation import ScanFrame, reading_groups


class DirectionBudget:
    """One page. Avoid repeated detection on logos and highly fragmented pages."""

    def __init__(self):
        self.pixels = 6_000_000
        self.blocks = 3

    def take(self, image):
        area = image.shape[0] * image.shape[1]
        if self.blocks < 1 or area > self.pixels:
            return False
        self.pixels -= area
        self.blocks -= 1
        return True


def _han(row):
    return sum("\u3400" <= c <= "\u9fff" for c in row.text)


def _like_columns(rows):
    """Detector sometimes reads across *columns*, even with high character scores."""
    if not 7 <= len(rows) <= 96:
        return False
    short = [r for r in rows if 3 <= len(r.text) <= 10 and _han(r) >= .8*len(r.text)]
    if len(short) < .72*len(rows):
        return False
    common = median(len(r.text) for r in short)
    if len(rows) < 1.3*common:
        return False
    lengths = [sorted(x for x, _ in r.box) for r in short]
    left = median(x[0] for x in lengths)
    right = median(x[-1] for x in lengths)
    width = right-left
    return width > 0 and sum(abs(x[0]-left)+abs(x[-1]-right) < .15*width
                             for x in lengths) >= .7*len(short)


def _column_turn(image, rows, classifier):
    """Test perpendicular strips. Never decide left/right by the number of words."""
    if not classifier:
        return 90
    lines = [r for r in rows if 3 <= len(r.text) <= 10 and _han(r) >= .8*len(r.text)]
    count = round(median(len(r.text) for r in lines))
    cells = [np.asarray(r.box) for r in lines if len(r.text) == count]
    if len(cells) < 3:
        return 90
    left = median(c[:, 0].min() for c in cells)
    right = median(c[:, 0].max() for c in cells)
    top = max(0, round(min(c[:, 1].min() for c in cells)))
    bottom = min(image.shape[0], round(max(c[:, 1].max() for c in cells)))
    span = (right-left)/count
    if span < 8 or bottom-top < 3*span or span*(bottom-top) > 125_000:
        return 90
    strips = []
    for i in range(1, min(count-1, 6)):
        x = max(0, round(left+i*span))
        right = min(image.shape[1], round(left+(i+1)*span))
        if right > x:
            strips.append(np.ascontiguousarray(np.rot90(image[top:bottom, x:right])))
    votes = classifier(strips)
    return 270 if len(votes) >= 2 and all(t == "180" and s >= .95 for t, s in votes) else 90


def _empty_proposal(image):
    """Only retry empty results that still contain several text-like lines."""
    from itertools import islice
    from .scan_lines import _strips

    height, width = image.shape[:2]
    if min(height, width) < 56 or image.ndim != 3 or image.shape[2] != 3:
        return None
    # A bounded sample avoids allocating page-sized binary masks on photos.
    step = max(1, (max(height, width)+1399)//1400)
    sample = image[::step, ::step]
    horizontal, vertical = [len(list(islice(_strips(pixels), 8)))
                            for pixels in (sample, np.rot90(sample))]
    if max(horizontal, vertical) < 3:
        return None
    return (90 if vertical > horizontal else 180), "empty"


def _missed_line(image, groups):
    """Probe the *start* of an apparent blank line. No guessing characters."""
    if len(groups) != 1:
        return None
    frame, records = groups[0]
    if frame.uncertain or not frame.turn or not 2 <= len(records) <= 512:
        return None
    upright = frame.image(image)
    height, width = upright.shape[:2]
    lines = []
    for r in frame.rows(records, image.shape):
        if len(r.text) < 5 or _han(r) < .65*len(r.text):
            continue
        xs, ys = zip(*r.box)
        pitch = (max(xs)-min(xs))/len(r.text)
        if 8 <= pitch <= 160 and .6*pitch <= max(ys)-min(ys) <= 1.8*pitch:
            lines.append((min(xs), (min(ys)+max(ys))*.5, pitch))
    for (a, u, p), (b, v, q) in zip(lines, lines[1:]):
        unit = (p+q)*.5
        if (not .76*p <= q <= 1.32*p or abs(a-b) > 2.3*unit
                or not 1.65*unit <= v-u <= 3.5*unit):
            continue
        y = .5*(u+v)
        x = min(a, b)
        strip = upright[max(0, round(y-.31*unit)):min(height, round(y+.31*unit)),
                        max(0, round(x)):min(width, round(x+2*unit))]
        if strip.size and .025 <= np.mean(strip < 160) <= .48:
            return frame.turn, "gap"
    return None


def _same_endpoint(first, second, turn, image):
    """One poorly read square, surrounded by the exact same long sentences."""
    if len(first) != len(second) or len(first) < 3:
        return False
    a = [r for r in first if len(r.text.strip()) == 1]
    b = [r for r in second if len(r.text.strip()) == 1]
    if len(a) != 1 or len(b) != 1 or not _han(b[0]):
        return False
    before, after = a[0], b[0]
    if not _han(before) and (before.confidence >= .8 or
                             sum(_han(r) >= 5 for r in first) < 2):
        return False
    # A square by itself may not tell up from down. Its position and the
    # matching, confidently upright surrounding sentences can corroborate it.
    context = [r for r in second if len(r.text) >= 5]
    upright = (len(context) >= 3 and all(r.reading_turn == 0 and r.direction_confidence >= .95
                                         and r.confidence >= .95 for r in context))
    if (before.reading_turn == turn or before.confidence >= .95 or after.confidence < .98
            or (after.direction_confidence < .9 and not upright) or after.reading_turn != 0):
        return False
    if (Counter(r.text for r in first if r is not before) !=
            Counter(r.text for r in second if r is not after)):
        return False
    h, w = image.shape[:2]
    frame = ScanFrame((0, 0, w, h), turn)
    x, y = zip(*before.box)
    a, b, c, d = frame.to_reading((min(x), min(y), max(x), max(y)))
    xs, ys = zip(*after.box)
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    return (min(c, x1)-max(a, x0) >= .65*max(c-a, x1-x0) > 0 and
            min(d, y1)-max(b, y0) >= .65*max(d-b, y1-y0) > 0)


def _proposal(records, enhanced):
    if not (2 <= len(records) <= 512 and
            all(isinstance(r, OCRResult) and len(r.box) == 4 for r in records)):
        return None
    usable = [r for r in records if r.confidence >= .85 and r.direction_confidence >= .90]
    if not usable:
        return None
    if _like_columns(usable) and all(not (r.reading_turn or 0) % 180 for r in usable):
        return 90, "columns"
    # Dense sideways rows can be detected down the columns, with a few
    # perpendicular fragments at their ends. One tiny fragment must not
    # veto a full grid. A genuine long row on the other axis still does.
    if 8 <= len(usable) <= 96:
        across = [r for r in usable if (r.reading_turn or 0) % 180]
        if across and all(len(r.text.strip()) <= 3 for r in across):
            grid = [r for r in usable if len(r.text.strip()) >= 4]
            if len(grid) >= .6 * len(usable) and _like_columns(grid):
                return 90, "columns"

    votes = Counter(r.reading_turn for r in usable if len(r.text.strip()) >= 5)
    if not votes:
        return None
    tall = [r.reading_turn for r in records if r.confidence >= .85 and len(r.text) >= 8
            and (r.reading_turn or 0) % 180]
    if (tall and len(set(tall)) == 1 and len(tall) <= 2 and len(records) >= 4
            and any(len(r.text) <= 4 and not (r.reading_turn or 0) % 180 for r in records)):
        return tall[0], "fragmented"
    turn, count = votes.most_common(1)[0]
    if not turn or count < 2 or count*3 < 2*sum(votes.values()):
        return None
    if count == 2 and len(records) >= 4 and turn % 180:
        return turn, "fragmented"
    if count < 3:
        return None
    if enhanced:
        # The even-sized erosion kernel is not rotation-invariant. Apply it
        # *after* turning the original pixels, especially for one-glyph lines.
        return turn, "enhanced"
    # A square endpoint is sometimes classified independently of its line.
    # Require a strong surrounding direction and an intact second transcript.
    if any(len(r.text.strip()) == 1 and (_han(r) or r.confidence < .8) and
           (r.reading_turn != turn or r.confidence < .96) for r in records):
        return turn, "endpoint"
    aligned = [r for r in usable if r.reading_turn == turn and len(r.text) >= 5]
    tilts = []
    for row in aligned:
        a, b, c, _ = row.box
        if turn % 180:
            tilts.append(abs(b[0]-c[0])/max(1, abs(a[0]-b[0])))
        else:
            tilts.append(abs(b[1]-a[1])/max(1, abs(b[1]-c[1])))
    if median(tilts) >= .12 or any(r.confidence < .9 for r in records if len(r.text) == 1):
        return turn, "skew"
    return None


def _improved(first, second, reason):
    """Do not replace established readings just because another score was higher."""
    if not second or len(second) > 512:
        return False
    if reason == "empty":
        return sum(len(row.text) >= 4 and row.confidence >= .90 and
                   row.direction_confidence >= .9 for row in second) >= 2
    old, new = [r.text for r in first], [r.text for r in second]
    if sum(map(len, new)) < .95*sum(map(len, old)):
        return False
    if reason == "columns":
        # Require the same physical characters, in substantially longer rows.
        before = Counter("".join(old))
        after = Counter("".join(new))
        return (len(new) >= 3 and median(map(len, new)) >= 1.5*median(map(len, old))
                and sum((before & after).values()) >= .85*sum(before.values()))
    # In a badly fragmented first pass, short perpendicular fragments are
    # unreliable. Preserve the long reliable runs including their multiplicity.
    if reason == "fragmented":
        if sum(map(len, new)) < 1.3*sum(map(len, old)):
            return False
        old = [s for s in old if len(s) >= 6]
    if reason == "enhanced":
        # Fragments may repeat a glyph at their seam. A small disagreement
        # outside a match is acceptable only with strong independent readings.
        before, after = Counter("".join(old)), Counter("".join(new))
        return (sum((before & after).values()) >= .94*sum(before.values())
                and median(r.confidence for r in second) >= .92)
    available = list(new)
    for word in sorted(old, key=len, reverse=True):
        match = next((i for i, t in enumerate(available) if word in t), None)
        if match is None:
            return False
        available[match] = available[match].replace(word, "\n", 1)
    return True


def match_guard(patterns, rules, names=None):
    """Never trade an established literal or rule hit for a longer transcript."""
    from .mixed_pdf import compile_active_patterns
    from .line_wrap import WrapMatcher

    compiled = [p for _, p in patterns] + compile_active_patterns(rules)

    def boundary_terms(rows):
        # A correction to a single square can otherwise erase the second
        # half of a valid wrapped word. This check may veto a retry only.
        # Actual joins still require layout, dividers and user confirmation.
        matcher = WrapMatcher(patterns, rules)
        if not matcher.active or len(rows) < 2:
            return
        width = max(x for r in rows for x, _ in r.box)
        height = max(y for r in rows for _, y in r.box)
        for frame, group in reading_groups(rows, (0, 0, width, height)):
            def order(row):
                xs, ys = zip(*row.box)
                x, y, _, _ = frame.to_reading((min(xs), min(ys), max(xs), max(ys)))
                return y, x
            ordered = sorted(group, key=order)
            for a, b in zip(ordered, ordered[1:]):
                left = a.text.rstrip()[-matcher.window:]
                right = b.text.lstrip()[:matcher.window]
                for _, _, term, _, _ in matcher._matches(left, right):
                    yield term

    def count(rows):
        result = Counter()
        for row in rows:
            for pattern in compiled:
                for match in pattern.finditer(row.text):
                    if match.end() > match.start():
                        result[match.group()] += 1
            if names:
                for name in names:
                    if name in row.text:
                        result[name] += row.text.count(name)
        result.update(boundary_terms(rows))
        return result

    return lambda old, new: bool(count(old) - count(new))


def scan_views(image, records, clip, recognize, budget, cancelled, issue, *,
               classifier=None, preprocess=None, protected=None):
    """Return frames with *upright* records. No second full scan of ordinary pages."""
    groups = reading_groups(records, clip)
    proposal = _proposal(records, preprocess is not None) if records else _empty_proposal(image)
    if not proposal:
        proposal = _missed_line(image, groups)
    if proposal and budget.take(image):
        turn, reason = proposal
        if cancelled():
            raise InterruptedError()
        try:
            if reason == "columns":
                turn = _column_turn(image, records, classifier)
            other = np.ascontiguousarray(np.rot90(image, turn//90))
            if preprocess is not None and reason != "columns":
                other = preprocess(other)
            second = recognize(other) or []
            if cancelled():
                raise InterruptedError()
            views = reading_groups(second, (0, 0, other.shape[1], other.shape[0]))
            if len(views) == 1:
                view, rows = views[0]
                combined = (turn + view.turn) % 360
                if (not view.uncertain and (combined == turn or reason == "empty"
                                            or reason == "columns" and combined % 180)
                        and (_improved(records, rows, reason) or
                             reason == "endpoint" and _same_endpoint(records, rows, turn, image))
                        and (not protected or not protected(records, rows))):
                    return [(ScanFrame(tuple(clip), combined), view.rows(rows, other.shape))]
        except InterruptedError:
            raise
        except Exception:
            issue("方向复读未完成，已保留首轮识别")
    if proposal and proposal[1] == "empty":
        issue("疑似有正文但未能读出，请核对页面方向和清晰度")
        return [(ScanFrame(tuple(clip), 0, uncertain=True), [])]
    if proposal and proposal[1] in ("fragmented", "columns", "gap"):
        # A plausible second axis without agreement must not become a success.
        issue("疑似密排或侧向文字，请核对阅读方向")
    return [(frame, frame.rows(rows, image.shape)) for frame, rows in groups]
