# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Read-only interference pass. Keep its lines out of first-pass OCR and name caches."""

import logging
import math

from PyQt6.QtCore import QRectF

from privacyguard.utils.literal_keywords import KEYWORD_RULE
from privacyguard.utils.pdf_hits import grouped_parts, token
from privacyguard.utils.watermark_proposals import novel_groups
from .line_wrap import WrapMatcher, image_dividers
from .mixed_pdf import collect_image_block_ocr_hits


class InterferencePage:
    """One page, independent quotas for geometry, crops and recognition.

    The caller has already resolved 90 degree turns and block origins. Match in
    the local deskewed space, then undo both rotations, never rasterize the PDF.
    """

    def __init__(self, deep):
        from .watermark_verify import WordChecks
        self.checks = WordChecks(deep)
        self.deep = deep
        self.pixels = 6_000_000
        self.blocks = 8 if deep else 2
        self.remaining = 64 if deep else 4
        self.triggered = self.limited = False
        self.used = 0
        self.proposals = []

    def read(self, worker, owner, engine, frame, pixels, records, page_bounds):
        from .watermark_read import read_interference
        if frame.uncertain and (records or not self.deep):
            self.limited = True
            return
        h, w = pixels.shape[:2]
        if min(w, h) < 56:
            return
        if not self.remaining or not self.blocks or w*h > self.pixels:
            self.limited = True
            return
        self.blocks -= 1
        self.pixels -= w*h
        try:
            view = read_interference(pixels, records, engine, worker.isInterruptionRequested,
                                     deep=self.deep, max_rows=self.remaining)
            if view is None:
                return
            self.triggered = True
            self.used += view.used
            self.remaining -= view.used
            self.limited |= view.limited
            if view.rows and not worker.isInterruptionRequested():
                def verify(singles, neighbors):
                    adjusted = any(isinstance(v, (int, float)) and v for v in (
                        worker.off_x, worker.off_w, worker.box_adjust_ratio))
                    return self.checks.check(singles, view.image, worker.scan_scale,
                                             engine.recognize_lines, worker.isInterruptionRequested,
                                             adjusted=adjusted, neighbors=neighbors)

                found = _matches(worker, owner, view, frame, page_bounds, self.deep, verify=verify)
                self.limited |= self.checks.limited
                self.proposals.extend(found)
        except InterruptedError:
            raise
        except Exception as error:
            # Optional inferences cannot undo a successful first pass or
            # turn a failure to read into a whole-block redaction.
            self.remaining = 0
            self.limited = True
            self.triggered = True
            logging.getLogger(__name__).debug("补读未完成 %s", type(error).__name__)

    def finish(self, initial):
        result = novel_groups(initial, self.proposals)
        return initial + result if result else initial


def _matches(worker, owner, view, frame, page_bounds, deep, *, verify=None, origin="watermark"):
    scale = worker.scan_scale
    h, w = view.image.shape[:2]
    local_clip = (0., 0., w/scale, h/scale)
    matcher = WrapMatcher(worker.keyword_patterns, worker.rules)
    pairs = []
    targeted = worker.keyword_label == "全文查找"
    results = []

    def measure(box, text, span, image):
        return worker.calculate_sub_rect(box, text, span, img_region=image)

    def inspect(lines, clip, image):
        if not matcher.active or len(lines) < 2:
            return ()
        import fitz
        dividers = [*image_dividers(image, clip, scale), *view.dividers(scale, clip)]

        def locate(row, start, end):
            box, text, _ = lines[row.index]
            rect = measure(box, text, (start, end), image)
            if rect is not None and rect.isValid():
                return fitz.Rect(rect.getCoords()) & fitz.Rect(clip)

        def collect():
            return matcher.image(lines, clip, scale, locate, dividers=dividers)

        pairs.extend(owner.call(collect))
        return matcher.suppressed

    # The matcher uses the same literal phrase, preset checksum and name
    # validators as first-pass OCR. Supply only this block's auxiliary rows.
    singles = collect_image_block_ocr_hits(
        None, worker.rules, scale, lambda _image: view.rows, measure,
        lambda rect, _clip: rect, image_clip_rects=[local_clip],
        render_clip_fn=lambda *_: (view.image, local_clip),
        keyword_patterns=worker.keyword_patterns, keyword_details=True,
        inspect_lines=inspect, is_cancelled_fn=worker.isInterruptionRequested)

    def project(bounds):
        left, top, right, bottom = view.to_source([v*scale for v in bounds])
        if not (left < right and top < bottom and
                all(math.isfinite(n) for n in (left, top, right, bottom))):
            return None
        x, y, _, _ = frame.upright
        box = QRectF(x+left/scale, y+top/scale, (right-left)/scale, (bottom-top)/scale)
        return frame.page_rect(box).intersected(page_bounds)

    def emit(boxes, rule, terms, literal):
        if not boxes or any(rect is None or not rect.isValid() for rect in boxes):
            return
        label = worker.keyword_replace_map.get(terms[0], "") if literal else ""
        rule_id = token(tuple(terms))
        prefix = "enh-" if origin == "enhance" else "wm-"
        group = prefix + token([tuple(round(x, 4) for x in r.getRect()) for r in boxes],
                               rule_id, rule, label, targeted)
        results.extend(grouped_parts(
            boxes, label, group, origin=origin, kind="deep" if deep else "quick",
            rule=rule, rule_id=rule_id, action="targeted" if targeted else "scan",
            status="suggested", review_hint="图像增强补读" if origin == "enhance" else "补读位置，请对照原图",
            conflict=literal and len({worker.keyword_replace_map.get(t, "") for t in terms}) > 1,
            **({"reading_turn": frame.turn} if frame.turn else {})))

    if verify and singles:
        neighbors = [QRectF(part.x0, part.y0, part.width, part.height)
                     for pair in pairs for part in pair.parts]
        singles = verify(singles, neighbors)
    for rect, matched, rule in singles:
        literal = rule == KEYWORD_RULE
        emit([project(rect.getCoords())],
             worker.keyword_label if literal else rule or worker._classify_rule(matched),
             matched if literal else (matched,), literal)
    for pair in pairs:
        literal = pair.rule == KEYWORD_RULE
        emit([project(tuple(part)) for part in pair.parts],
             worker.keyword_label if literal else pair.rule, pair.terms or (pair.term,), literal)
    return results
