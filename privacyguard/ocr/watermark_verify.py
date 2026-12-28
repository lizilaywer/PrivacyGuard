# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Check candidate words against the actual pixels before offering a mask."""

import math

import cv2
from PyQt6.QtCore import QRectF


class WordChecks:
    """Bounded local reads. Use the same engine, no second detector or file."""

    def __init__(self, deep):
        self.left = 24 if deep else 4
        self.pixels = 160_000 if deep else 36_000
        self.limited = False
        self.deep = deep

    def check(self, singles, image, scale, recognize, cancelled):
        if not singles:
            return []
        from privacyguard.utils.literal_keywords import KEYWORD_RULE
        from .scan_lines import _units
        h, w = image.shape[:2]
        accepted = {}
        wanted = {}
        # A multi-rule union need not equal any one of its member literals.
        # Never infer a different rule or replacement from a local reading.
        for index, item in enumerate(singles):
            rect, matched, rule = item
            terms = matched if rule == KEYWORD_RULE else (matched,)
            if len(terms) != 1:
                self.limited = True
                continue
            term = "".join(terms[0].split())
            if not term or len(term) > 48 or not rect.isValid():
                self.limited = True
                continue
            wanted[index] = term

        def check_batch(requests):
            if not requests:
                return
            if cancelled():
                raise InterruptedError()
            replies = recognize([p for _, _, p in requests])
            if len(replies) != len(requests):
                raise ValueError("Incomplete candidate verification")
            best = {}
            for (index, box, _), (text, score) in zip(requests, replies):
                if ("".join(text.split()) == wanted[index] and .88 <= score <= 1
                        and score > best.get(index, -1)):
                    accepted[index] = box
                    best[index] = score
            if cancelled():
                raise InterruptedError()

        # A word visible in the whole line may actually sit just left or
        # right of the measured crop. Limit correction to one character.
        for shifts in ((0,), (-.5, .5), (-1., 1.)):
            if not self.left or (shifts != (0,) and not self.deep):
                break
            requests = []
            for index, term in wanted.items():
                if index in accepted or not self.left:
                    continue
                box = singles[index][0]
                unit = min(box.height(), box.width() / _units(term))
                for delta in shifts:
                    if not self.left or (delta and len(term) < 2):
                        break
                    rect = box.translated(unit*delta, 0.)
                    x, y, r, b = (v*scale for v in rect.getCoords())
                    x, y = math.floor(x), math.floor(y)
                    r, b = math.ceil(r), math.ceil(b)
                    size = (r-x+6)*(b-y+6)
                    if not (0 <= x < r <= w and 0 <= y < b <= h and 0 < size <= min(28000, self.pixels)):
                        continue
                    self.left -= 1
                    self.pixels -= size
                    crop = cv2.copyMakeBorder(image[y:b, x:r], 3, 3, 3, 3, cv2.BORDER_CONSTANT,
                                              value=(255,)*3)
                    requests.append((index, QRectF(rect), crop))
                if len(requests) >= 6:
                    check_batch(requests)
                    requests = []
            check_batch(requests)
        self.limited |= len(accepted) != len(singles)
        return [(accepted[i], matched, rule) for i, (_, matched, rule) in enumerate(singles) if i in accepted]
