# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
OCR 引擎基类和数据结构
提供统一的 OCR 结果格式，无论使用哪个引擎
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List
import numpy as np


@dataclass
class CharInfo:
    """可选单字符坐标；start 为原识别文本偏移，未知时不用于精确遮罩。"""
    char: str
    box: List[List[float]]  # 四点坐标 [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
    confidence: float
    start: int = -1


@dataclass
class OCRResult:
    """OCR 识别结果 - 统一格式"""
    text: str           # 完整文本
    box: List[List[float]]  # 整行框四点坐标
    chars: List[CharInfo]   # 可选字符列表；不可靠或旧引擎返回 []
    confidence: float
    engine: str         # 来源引擎标识 "rapidocr" 或 "paddleocr"
    # Counterclockwise rotation in degrees applied to the recognized row.
    # Box coordinates still refer to the original image.
    reading_turn: int | None = None
    direction_confidence: float = 0.0


class BaseOCREngine(ABC):
    """OCR 引擎抽象基类"""

    name: str = "base"
    supports_char_level: bool = False

    @abstractmethod
    def recognize(self, image: np.ndarray) -> List[OCRResult]:
        """
        识别图像中的文字

        Args:
            image: OpenCV 格式图像 (BGR)

        Returns:
            List[OCRResult]: 识别结果列表
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """
        检查引擎是否可用（依赖是否安装、模型是否存在）

        Returns:
            bool: 引擎是否可用
        """
        pass

    def warmup(self) -> bool:
        """
        预热引擎（可选，用于提前加载模型）

        Returns:
            bool: 预热是否成功
        """
        return True
