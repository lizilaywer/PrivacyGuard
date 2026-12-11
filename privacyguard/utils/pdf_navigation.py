# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""PDF preview input preferences and gesture state, independent of Qt."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


PINCH_GAINS = {"gentle": 0.38, "balanced": 0.65, "fast": 1.0}
WHEEL_STEPS = {"gentle": 0.05, "balanced": 0.10, "fast": 0.15}
EDGE_DISTANCES = {"guarded": 86, "quick": 44, "off": None}
GESTURE_GAP = 0.45


@dataclass(frozen=True)
class PdfNavigationPreferences:
    pinch: str = "balanced"
    wheel: str = "balanced"
    edge: str = "guarded"

    @classmethod
    def from_value(cls, value):
        value = value if isinstance(value, Mapping) else {}
        defaults = cls()

        def choice(key, allowed):
            entry = value.get(key)
            return entry if isinstance(entry, str) and entry in allowed else getattr(defaults, key)

        return cls(choice("pinch", PINCH_GAINS), choice("wheel", WHEEL_STEPS), choice("edge", EDGE_DISTANCES))

    def to_value(self):
        return {"pinch": self.pinch, "wheel": self.wheel, "edge": self.edge}

    def pinch_log_delta(self, value):
        if not isfinite(value):
            return 0.0
        return max(-0.12, min(0.12, value)) * PINCH_GAINS[self.pinch]

    def wheel_delta(self, pixels, degrees):
        travel = pixels / 90 if pixels else degrees / 120
        return max(-1.25, min(1.25, travel)) * WHEEL_STEPS[self.wheel]

    @property
    def edge_distance(self):
        return EDGE_DISTANCES[self.edge]


class Gesture:
    """Accumulate small events without treating inertia as a fresh gesture."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.last = None
        self.first = True
        self.travel = 0.0
        self.turned = False
        self.fine_wheel = False

    def observe(self, now, *, begin=False, phased=False, momentum=False):
        if not momentum and (begin or self.last is None or
                             (not phased and now - self.last > GESTURE_GAP)):
            self.reset()
        self.last = now

    def add(self, delta):
        if delta * self.travel < 0:
            self.travel = 0.0
        self.travel += delta

    def step(self, delta, threshold):
        self.add(delta)
        if abs(self.travel) < threshold:
            return 0
        direction = 1 if self.travel > 0 else -1
        self.travel = 0.0
        return direction

    def take_first(self):
        first, self.first = self.first, False
        return first
