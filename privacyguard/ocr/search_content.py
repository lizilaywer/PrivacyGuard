# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Bounded mixed-page search OCR and document/model-bound session cache."""
import hashlib
from functools import lru_cache
from pathlib import Path

import fitz
import cv2
import numpy as np

from .mixed_pdf import collect_embedded_image_clip_rects
from privacyguard.utils.exceptions import OCRInspectionError


@lru_cache(maxsize=12)
def _model_hash(path, size, modified):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def model_signature():
    from .model_paths import local_model_params
    from importlib.metadata import version
    values = [version("rapidocr"), version("onnxruntime"), "search-v10:scale2:watermark"]
    for path in local_model_params().values():
        info = Path(path).stat()
        values.append(_model_hash(path, info.st_size, info.st_mtime_ns))
    return hashlib.sha256("|".join(values).encode()).hexdigest()


def bind_document_cache(cache, pdf_bytes):
    fingerprint = hashlib.sha256(pdf_bytes).hexdigest()
    if cache.get("_document") not in (None, fingerprint):
        cache.clear()
    cache["_document"] = fingerprint


def bind_model_cache(cache):
    signature = model_signature()
    if cache.get("_model") not in (None, signature):
        for key in list(cache):
            if isinstance(key, int):
                del cache[key]
    cache["_model"] = signature


def cache_result(cache, page_index, record):
    def size(value):
        if not isinstance(value, dict):
            return len(str(value))*2
        return (len(value.get("text", ""))*2 + len(value.get("spans", []))*160
                + value.get("_prior_bytes", 0)
                + sum(size(extra) for extra in value.get("supplements", ())))
    # Estimated text/coordinate budget, not a whole-process memory guarantee.
    if isinstance(record, dict) and record.get("regions"):
        record["_prior_bytes"] = sum(
            160 + len(text)*2 for region in record["regions"] if len(region) > 3
            for text, _ in (region[3] or ())
        ) + sum(160 for region in record["regions"] if len(region) > 5)
    if size(record) > 8*1024*1024:
        return
    cache[page_index] = record
    while sum(size(value) for key, value in cache.items() if isinstance(key, int)) > 8*1024*1024:
        oldest = next(key for key in cache if isinstance(key, int))
        del cache[oldest]


def ocr_search_regions(page, engine, mixed=False, cancelled=lambda: False, regions=None, issues=None,
                       *, read_page=None, supplements=None):
    from .mixed_pdf import checked_image_clips
    from .direction_retry import DirectionBudget, scan_views
    budget = DirectionBudget()

    def incomplete(reason):
        if issues is None:
            raise OCRInspectionError(reason)
        if reason not in issues:
            issues.append(reason)
    def clips_for(page):
        if mixed:
            clips = [fitz.Rect(*bounds) for bounds in collect_embedded_image_clip_rects(page.get_text("dict"))]
            clips = [(clip * page.rotation_matrix).normalize() if page.rotation else clip for clip in clips]
        else:
            clips = [page.rect]
        return checked_image_clips(page.rect, clips, 2, incomplete)

    def render(page):
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=fitz.Rect(bounds), alpha=False, annots=False)
        array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        return array, pix.x, pix.y

    read = read_page or (lambda fn: fn(page))
    clips = read(clips_for)
    parts, spans, offset = [], [], 0

    def append_frame(frame, image, results, x0, y0):
        nonlocal offset
        height, width = image.shape[:2]
        rules = None
        def bounds_for(result):
            xs, ys = zip(*result.box)
            return ((min(xs)+x0)/2, (min(ys)+y0)/2,
                    (max(xs)-min(xs))/2, (max(ys)-min(ys))/2)

        if regions is not None and results:
            from .scan_lines import recover_rows, row_bands
            try:
                if not frame.uncertain:
                    results = recover_rows(image, results, engine, cancelled)
            except InterruptedError:
                raise
            except Exception:
                incomplete("密排文字补查未完成")
            bands = row_bands(image, results)
            from .line_wrap import image_dividers
            origin = (x0/2, y0/2, (x0+width)/2, (y0+height)/2)
            prior = tuple((r.text, bounds_for(r)) for r in getattr(results, "original", ())
                          if r.confidence >= .5 and r.text)
            if max(len(results), len(prior)) > 1:
                rules = image_dividers(image, origin, 2, bands=bands)
            region = (origin, rules or ())
        for i, result in sorted(enumerate(results), key=lambda item: (
                min(p[1] for p in item[1].box), min(p[0] for p in item[1].box))):
            if result.confidence < .5 or not result.text:
                continue
            # Pixmap integer origin includes rounding at the clip boundary.
            rect = bounds_for(result)
            if regions is not None:
                band = tuple((y0 + v)/2 for v in bands[i]) if i in bands else None
                # Retain the original layout once per clip, never as extra text hits.
                paired = getattr(bands, "paired", {}).get(i)
                if paired:
                    top, bottom, pair = paired
                    paired = ((y0+top)/2, (y0+bottom)/2, pair)
                skew = getattr(bands, "skew", {}).get(i)
                if frame.turn:
                    # Keep the optional prior rows iterable, even without a
                    # recovery pass. Cache accounting must not suppress hits.
                    regions.append((*region, band, prior, paired,
                                    skew.display(2, y0/2) if skew else None, frame))
                elif skew:
                    regions.append((*region, band, prior, paired, skew.display(2, y0/2)))
                elif paired:
                    regions.append((*region, band, prior, paired))
                else:
                    regions.append((*region, band, prior) if prior else (*region, band))
                prior = ()
            if frame.turn:
                x, y, w, h = rect
                a, b, c, d = frame.to_page((x, y, x+w, y+h))
                rect = a, b, c-a, d-b
            parts.append(result.text)
            spans.append((offset, offset+len(result.text), rect))
            offset += len(result.text)+1
        # Reuse existing table barriers for auxiliary reads when available.
        return rules

    for bounds in clips:
        if cancelled():
            raise InterruptedError()
        try:
            array, x0, y0 = read(render)
            height, width = array.shape[:2]
            image = cv2.cvtColor(array[:, :, :3], cv2.COLOR_RGB2BGR)
            results = engine.recognize(image) or []
        except InterruptedError:
            raise
        except Exception:
            incomplete("图片读取或识别失败")
            continue
        if (not results and int(image.max()) - int(image.min()) < 8) or any(
                r.confidence < .5 or "□" in r.text or "\ufffd" in r.text for r in results):
            incomplete("图片文字无法判读或置信度低")
        origin = (x0/2, y0/2, (x0+width)/2, (y0+height)/2)
        views = scan_views(image, results, origin, engine.recognize, budget, cancelled, incomplete,
                           classifier=getattr(engine, "classify_lines", None))
        for frame, rows in views:
            if cancelled():
                raise InterruptedError()
            upright = frame.image(image)
            dividers = append_frame(frame, upright, rows, x0, y0)
            if supplements is not None and len(views) == 1:
                try:
                    supplements.read(upright, frame, rows, engine, cancelled, dividers)
                except InterruptedError:
                    raise
                except Exception:
                    incomplete("水印干扰补查未完成，已保留首轮识别")
    return "\n".join(parts), spans
