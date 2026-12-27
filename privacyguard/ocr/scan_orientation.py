# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Recover the reading frame of each scan without changing PDF coordinates.

Angles below are counterclockwise degrees, for pixel *edges*, not indices.
A frame starts at the rounded render origin, even for embedded fractional clips.
No PDF objects, images or recognized text are kept in a frame.
"""

from collections import Counter
from dataclasses import dataclass, replace
import math

import numpy as np


def _axis(box):
    """RapidOCR 3.9.2 rotates its tall crops before running the 0/180 classifier."""
    a, b, c, d = box
    width = int(max(math.dist(a, b), math.dist(c, d)))
    height = int(max(math.dist(a, d), math.dist(b, c)))
    return 90 if width and height >= 1.5 * width else 0


def _row_evidence(engine, detected, classified, recognized):
    """Keep only rows surviving both the blank and text score filters."""
    boxes, votes = detected.boxes, classified.cls_res
    texts, scores = recognized.txts, recognized.scores
    if boxes is None or votes is None or texts is None or scores is None:
        return ()
    if not len(boxes) == len(texts) == len(scores) == len(votes):
        return ()
    evidence = []
    for box, (label, confidence), text, score in zip(boxes, votes, texts, scores):
        if not text.strip() or score < engine.text_score:
            continue
        if label not in ("0", "180") or not 0 <= confidence <= 1:
            return ()
        # Match the classifier's actual rotation, including its strict threshold.
        inverted = label == "180" and confidence > engine.text_cls.cls_thresh
        evidence.append((text, (_axis(box) + 180 * int(inverted), float(confidence))))
    return evidence


def recognize_with_directions(engine, image, *, characters=False):
    """Use the pinned engine's own pipeline, inside RapidOCREngine's lock.

    Its public result drops the crop rotations. Collect them *before* the
    finalizer mutates the row arrays. Don't toggle the shared detector flags,
    install hooks, or run detection / classification a second time.
    """
    if (type(engine).__module__ != "rapidocr.main" or
            not all(callable(getattr(engine, name, None)) for name in
                    ("load_img", "preprocess_img", "run_ocr_steps", "build_final_output"))):
        if characters:
            return engine(image, return_word_box=True, return_single_char_box=True), ()
        return engine(image), ()
    if characters:
        engine.update_params(return_word_box=True, return_single_char_box=True)
    original = engine.load_img(image)
    prepared, ops = engine.preprocess_img(original)
    det, cls, rec, crops = engine.run_ocr_steps(prepared, ops)
    try:
        evidence = _row_evidence(engine, det, cls, rec)
    except (AttributeError, ValueError, IndexError, TypeError, OverflowError):
        evidence = ()
    output = engine.build_final_output(original, det, cls, rec, crops, ops)
    texts = getattr(output, "txts", None)
    if evidence and texts is not None and tuple(t for t, _ in evidence) == tuple(texts):
        return output, tuple(pair for _, pair in evidence)
    return output, ()


def rotate_edges(bounds, width, height, turn):
    """Quarter-turn a rectangle about a local raster's top-left edge."""
    a, b, c, d = bounds
    if turn == 90:
        return b, width-c, d, width-a
    if turn == 180:
        return width-c, height-d, width-a, height-b
    if turn == 270:
        return height-d, a, height-b, c
    if turn:
        raise ValueError("Invalid reading direction")
    return a, b, c, d


def _turn_points(box, width, height, turn):
    points = [(float(x), float(y)) for x, y in box]
    for _ in range(turn // 90):
        points = [(y, width-x) for x, y in points]
        points = points[1:] + points[:1]  # top-right becomes top-left
        width, height = height, width
    return [list(p) for p in points]


@dataclass(frozen=True)
class ScanFrame:
    clip: tuple
    turn: int = 0
    uncertain: bool = False

    @property
    def upright(self):
        x, y, u, v = self.clip
        return (x, y, x+v-y, y+u-x) if self.turn % 180 else self.clip

    def _map(self, bounds, inverse):
        if not self.turn:
            return tuple(bounds)
        x, y, u, v = self.upright if inverse else self.clip
        a, b, c, d = bounds
        a, b, c, d = rotate_edges((a-x, b-y, c-x, d-y), u-x, v-y,
                                   (-self.turn) % 360 if inverse else self.turn)
        return a+x, b+y, c+x, d+y

    def to_page(self, bounds):
        return self._map(bounds, True)

    def to_reading(self, bounds):
        return self._map(bounds, False)

    def page_rect(self, rect):
        from PyQt6.QtCore import QRectF

        if not self.turn:
            return rect
        a, b, c, d = self.to_page(rect.getCoords())
        return QRectF(a, b, c-a, d-b)

    def candidates(self, pairs):
        """Called on the document owner, after matching in the reading frame."""
        if not self.turn:
            return pairs
        import fitz

        return [replace(pair, parts=tuple(fitz.Rect(self.to_page(r)) for r in pair.parts),
                        reading_turn=self.turn) for pair in pairs]

    def image(self, pixels):
        # Views only. The OCR backend sees contiguous input when actually needed.
        return np.rot90(pixels, self.turn//90) if self.turn else pixels

    def rows(self, records, shape):
        if not self.turn:
            return records
        from .base import OCRResult, CharInfo
        height, width = shape[:2]

        def turn_box(box):
            return _turn_points(box, width, height, self.turn)

        result = []
        for r in records:
            chars = [replace(c, box=turn_box(c.box)) for c in (getattr(r, "chars", ()) or ())
                     if isinstance(c, CharInfo) and len(c.box) == 4]
            if isinstance(r, OCRResult):
                result.append(replace(r, box=turn_box(r.box), chars=chars, reading_turn=0))
            else:
                result.append(OCRResult(r.text, turn_box(r.box), chars,
                                        getattr(r, "confidence", .9), getattr(r, "engine", ""), 0))
        return sorted(result, key=lambda r: (min(p[1] for p in r.box), min(p[0] for p in r.box)))


def reading_groups(records, clip):
    """Partition conflicting text directions. Short square glyphs follow dominant print.

    No aspect ratio of the *page* is used. A letterhead or sparse stamp must
    not rotate unrelated paragraphs. Never join two different reading frames.
    """
    if not records:
        return [(ScanFrame(tuple(clip)), records)]
    rows = []
    votes = Counter()
    for r in records:
        text = getattr(r, "text", "").strip()
        try:
            box = r.box
            x, y = zip(*box)
            w, h = max(x)-min(x), max(y)-min(y)
            axis = _axis(box)
        except (AttributeError, TypeError, ValueError, OverflowError):
            rows.append((None, False, False))
            continue
        turn = getattr(r, "reading_turn", None)
        # A nearly square single character cannot establish the writing axis.
        elongated = min(w, h) > 0 and max(w, h) >= 1.45*min(w, h) and len(text) > 1
        trusted = (turn in (0, 90, 180, 270) and getattr(r, "direction_confidence", 0) >= .90
                   and getattr(r, "confidence", 0) >= .65)
        if turn not in (0, 90, 180, 270):
            turn = axis
        if elongated and trusted:
            votes[turn] += 1
        rows.append((turn, elongated, trusted))

    dominant, count = votes.most_common(1)[0] if votes else (0, 0)
    clear = count >= 2 and count >= .75 * sum(votes.values())
    groups = {}
    unsure = set()
    for row, (turn, elongated, trusted) in zip(records, rows):
        if not elongated and clear:
            turn = dominant
        elif turn is None or not elongated and not trusted:
            turn = 0
        elif not trusted and clear and turn % 180 == dominant % 180:
            turn = dominant
        if turn and not clear:
            unsure.add(turn)
        groups.setdefault(turn, []).append(row)
    mixed = len(groups) > 1
    return [(ScanFrame(tuple(clip), angle, angle in unsure or mixed and (not clear or angle != dominant)),
             subset if mixed else records)
            for angle, subset in groups.items()]


def coherent_page(groups):
    """A single inverted caption must not veto a clear body on the same axis."""
    if len(groups) == 1:
        return True
    if len(groups) != 2:
        return False
    (body, lines), (other, caption) = sorted(groups, key=lambda item: -len(item[1]))
    return (not body.uncertain and other.uncertain and (body.turn-other.turn) % 360 == 180
            and len(lines) >= 8 and len(caption) == 1
            and sum(len(r.text) for r in lines) >= 10*len(caption[0].text))


def implausible_width(rect, turn, term):
    """Never present a collapsed multi-glyph keyword box as a complete scan."""
    from .glyph_bounds import is_han_run
    if len(term) < 2 or not is_han_run(term):
        return False
    w, h = rect.width(), rect.height()
    if turn % 180:
        w, h = h, w
    return w < h * .32 * len(term)


def _short_selection(image, engine, previous, records):
    """Two agreeing reads of a tightly selected single Han line, never a page."""
    height, width = image.shape[:2]
    if (min(width, height) < 16 or not 1.6 <= max(width, height)/min(width, height) <= 10
            or height*width > 192_000 or len(records) > 3 or len(previous) > 12):
        return None
    if (len(records) == 1 and len(previous) >= 2 and records[0].confidence >= .97
            and getattr(records[0], "direction_confidence", 0.) >= .94
            and max(width, height) <= 1.18*len(previous)*min(width, height)):
        return None
    import cv2
    from .glyph_bounds import is_han_run

    turn = 90 if height > width else 0
    crop = np.ascontiguousarray(np.rot90(image, turn//90))
    h, w = crop.shape[:2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    ink = gray < 175
    if not .025 <= ink.mean() <= .56:
        return None
    # Reject distinct rows, even if the recognizer tries to concatenate them.
    bands = ink.mean(axis=1) > .025
    spaces = np.flatnonzero(bands)
    if (len(spaces) < .45*h or np.diff(spaces).max(initial=0) > .18*h
            or np.diff(np.flatnonzero(ink.any(axis=0))).max(initial=0) > .5*h):
        return None
    [(label, confidence)] = engine.classify_lines([crop])
    if label not in ("0", "180") or not .94 <= confidence <= 1:
        return None
    if label == "180":
        turn += 180
        crop = np.ascontiguousarray(np.rot90(crop, 2))
    resized = cv2.resize(crop, None, fx=.55, fy=.55, interpolation=cv2.INTER_AREA)
    (word, a), (other, b) = engine.recognize_lines([crop, resized])
    if (word != other or not .95 <= min(a, b) <= max(a, b) <= 1
            or not is_han_run(word) or len(word) < 2 or not .62 <= w/h/len(word) <= 1.4):
        return None
    # A trustworthy, complete detection takes precedence over a conflicting
    # direct read. The recovery may still extend a truncated prefix.
    if (len(records) == 1 and records[0].confidence >= .97 and len(previous) >= 2
            and previous not in word):
        return None
    return word, turn


def read_selection(image, records, engine=None):
    """Maintain reading order on a hand-selected image without moving its mask."""
    from .scan_lines import selection_text

    groups = reading_groups(records, (0, 0, image.shape[1], image.shape[0]))
    parts = [selection_text(frame.rows(rows, image.shape)) for frame, rows in groups]
    text = "\n".join(p for p in parts if p)
    if engine is not None:
        try:
            recovered = _short_selection(image, engine, text, records)
            if recovered:
                return recovered
        except InterruptedError:
            raise
        except Exception:
            # The editable detection must survive optional classifier failures.
            pass
    return text, groups[0][0].turn if len(groups) == 1 else 0
