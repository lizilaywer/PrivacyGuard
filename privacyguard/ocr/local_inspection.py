# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Optional bounded small-text/QR inspection, returning manual candidates only.

Uses the already-loaded Small OCR model and OpenCV. No new model, network,
persisted OCR text or automatic replacement; visible line boxes are candidates.
"""
import math
import time

import cv2
import fitz
import numpy as np

from privacyguard.utils.exceptions import OCRInspectionError


def _render_for_inspection(page):
    scale = min(3.0, math.sqrt(8000000 / max(1, page.rect.width * page.rect.height)))
    if scale < 1:
        raise OCRInspectionError("页面过大，请先截取需要复查的区域。")
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, annots=False)
    image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    return image, scale, (page.rect.x0, page.rect.y0, page.rect.width, page.rect.height)


def inspect_page(page, engine, cancelled=lambda: False, max_seconds=20, *, read_page=None):
    from PyQt6.QtCore import QRectF
    started = time.monotonic()
    read = read_page or (lambda fn: fn(page))
    image, scale, extent = read(_render_for_inspection)
    page_rect = QRectF(*extent)
    image = np.ascontiguousarray(image[:, :, :3][:, :, ::-1])
    candidates = []
    seen = []

    def add(points, kind, confidence=None):
        bounds = np.asarray(points, dtype=float).reshape(-1, 2)
        if not np.isfinite(bounds).all():
            return
        x0, y0 = bounds.min(axis=0) / scale
        x1, y1 = bounds.max(axis=0) / scale
        rect = QRectF(x0, y0, x1-x0, y1-y0).intersected(page_rect)
        if rect.isEmpty() or rect.width() < 1 or rect.height() < 1:
            return
        def area(r):
            return r.width() * r.height()
        if any(area(rect.intersected(other)) / max(1, min(area(rect), area(other))) > .85 for other in seen):
            return
        seen.append(rect)
        candidates.append({"geometry": list(rect.getRect()), "kind": kind, "confidence": confidence})

    # Two overlapping horizontal tiles keep a small page's letters large
    # without a second whole-document scan. Never shrink below original scale.
    height = image.shape[0]
    cuts = [(0, height)] if height <= 1800 else [(0, height//2+100), (height//2-100, height)]
    for top, bottom in cuts:
        if cancelled():
            return candidates, "已取消，保留已找到的候选"
        if time.monotonic() - started > max_seconds:
            return candidates, "达到时间上限，当前页补查未完成"
        for result in engine.recognize(image[top:bottom]):
            if result.confidence < .5:
                continue
            points = [[x, y+top] for x, y in result.box]
            add(points, "文字行候选", float(result.confidence))
            if len(candidates) >= 150:
                return candidates, "达到 150 项上限，当前页补查未完成"
    if not cancelled() and time.monotonic() - started <= max_seconds:
        # Detection only: never decode, store or visit QR payloads.
        detector = cv2.QRCodeDetector()
        found, points = detector.detectMulti(image)
        if found and points is not None:
            for box in points:
                add(box, "二维码图案候选")
    if cancelled():
        return candidates, "已取消，保留已找到的候选"
    return candidates, "本页补查完成；候选仍需人工选择，不能保证识别所有敏感内容"
