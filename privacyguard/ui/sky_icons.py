# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""A 清风蓝样稿的 24 单位线图。只打包路径，使用时由 Qt 生成常用尺寸。"""

from functools import lru_cache

from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer


PATHS = {
    "file": "M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8m-8 4h6",
    "folder": "M3 18V5h7l2 2h9v4M3 19l3-9h16l-3 9z",
    "shield": "M12 2l9 4v6c0 4-5 8-9 10-4-2-9-6-9-10V6z M8 12l3 3 5-6",
    "help": "M2 5q5-2 10 1 5-3 10-1v15q-5-2-10 0-5-2-10 0zM12 6v14",
    "feedback": "M4 4h16v13H9l-5 4zM8 9h8m-8 4h5",
    "out": "M12 15V3m-5 5 5-5 5 5M4 13v7h16v-7",
    "down": "M5 9l7 7 7-7",
    "right": "M9 5l7 7-7 7",
    "left": "M15 5l-7 7 7 7",
    "first": "M6 5v14M18 5l-7 7 7 7",
    "last": "M18 5v14M6 5l7 7-7 7",
    "plus": "M5 12h14M12 5v14",
    "minus": "M5 12h14",
    "x": "M5 5l14 14M19 5 5 19",
    "win": "M4 4h16v16H4z",
    "gear": "M10 2h4l1 3 2 1 3-.5 2 3.5-2 2v2l2 2-2 3.5-3-.5-2 1-1 3h-4l-1-3-2-1-3 .5L2 15l2-2v-2L2 9l2-3.5L7 6l2-1z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
    "grid": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "panels": "M3 3h18v18H3z M9 3v18M6 7v1m0 3v1m0 3v1",
    "pin": "M5 3h14v18l-7-5-7 5z",
    "search": "M17 10A7 7 0 1 1 3 10a7 7 0 1 1 14 0M15 15l6 6",
    "lock": "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
    "undo": "M4 5v6h6M4 11Q11 2 18 9q3 3 2 9",
    "redo": "M20 5v6h-6M20 11Q13 2 6 9q-3 3-2 9",
    "reset": "M4 4v6h6M4 10a8.5 8.5 0 1 1 0 5",
    "more": "M4 12h.1M12 12h.1M20 12h.1",
    "fit": "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5M9 8h6v8H9z",
    "scan": "M3 8V4h5m8 0h5v4M3 16v4h5m8 0h5v-4M2 12h20M8 8h8m-8 8h8",
    "review": "M8 5H4v16h16V5h-4M8 3h8v4H8zM8 14l3 3 5-6",
    "eraser": "M11 20H8l-6-6L14 2l8 8-11 10h11M7 9l8 8",
    "pen": "M3 20l2-6L16 3l5 5-11 11zM13 6l5 5M15 20h6",
    "phone": "M8 2h8q3 0 3 3v14q0 3-3 3H8q-3 0-3-3V5q0-3 3-3M11 18h2",
    "id": "M2 5h20v14H2zM10 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0M5 16q3-5 6 0M14 10h5m-5 4h3",
    "user": "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2q0-5 8-5t8 5v2",
    "check": "M4 12l5 5L20 6",
    "warning": "M12 3L2 21h20zM12 9v5m0 3v.5",
    "stamp": "M3 21h18M4 17v-4h4q3 0 1-5a3.5 3.5 0 1 1 6 0q-2 5 1 5h4v4z",
    "hide": "M3 3l18 18M10 5q7-1 12 7l-3 4M6 7l-4 5q5 9 14 6M9 10a3 3 0 0 0 4 4",
    "eye": "M2 12Q12-3 22 12 12 27 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    "crop": "M5 2v17h17M2 5h17v17M9 15L22 2",
    "cut": "M9 5L21 19M9 19L21 5M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    "trash": "M3 6h18m-12 0V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7",
    "copy": "M8 8h13v13H8zM16 5V3H3v13h2",
    "arrow": "M3 12h18m-7-7 7 7-7 7",
    "text": "M4 7V4h16v3M12 4v16m-4 0h8",
    "wrap": "M3 6h17M3 11h14a3.5 3.5 0 0 1 0 7h-6m3-3-3 3 3 3M3 18h3",
    "img": "M3 3h18v18H3zM3 17l6-6 5 5 3-4 4 4M16 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2",
    "sliders": "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z",
    "tag": "M3 3h9l9 9-9 9-9-9zM8 8h.1",
    "layers": "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
    "list": "M3 6h2m4 0h12M3 12h2m4 0h12M3 18h2m4 0h12",
    "qr": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h4v4m-7-1v1m7-7v1",
    "home": "M2 11l10-9 10 9M5 9v12h5v-7h4v7h5V9",
    "filter": "M3 4h18l-7 8v7l-4 2v-9z",
    "palette": "M13 21A9 9 0 1 1 21 10q0 5-5 4t-2 5zM7 10h.3M11 6h.3M16 8h.3M7 15h.3",
    "arrup": "M5 14l7-7 7 7",
    "magnify": "M17 10A7 7 0 1 1 3 10a7 7 0 1 1 14 0M15 15l6 6M7 10h6M10 7v6",
    "tools": "M3 3h7v7H3zM14 6.5l3.5-3.5L21 6.5 17.5 10zM3 14h7v7H3zM14 14h7v7h-7z",
    "info": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M11 11h1v5h1M12 7v.5",
    "monitor": "M3 4h18v13H3zM9 21h6M12 17v4",
    "target": "M12 2v4m0 12v4M2 12h4m12 0h4M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    "pass": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
    "cancel": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9l6 6m0-6-6 6",
    "report": "M5 3h14v18H5zM9 7h6M9 12h6m-6 5h3",
    "attach": "M16 7L9 14a2 2 0 1 0 3 3l7-7a4 4 0 0 0-6-6l-9 9a6 6 0 0 0 9 9l9-9",
    "hand": "M7 11V5q2-3 3 0v6-8q1.5-2 3 0v8-7q2-2 3 0v7-4q2-2 3 0v8q0 7-6 7H9l-6-8q-1-4 4-1z",
    "mask": "M3 5h18v14H3zM6 9h12v6H6z M8 12h8",
    "drag": "M9 6h.1M15 6h.1M9 12h.1M15 12h.1M9 18h.1M15 18h.1",
    "arrowDown": "M12 4v16M5 13l7 7 7-7",
    "arrowUp": "M12 20V4M5 11l7-7 7 7",
    "contrast": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 3v18",
    "dots": "M5 6l2 2 3-4M5 16l2 2 3-4M13 6h8m-8 10h8",
    "snip": "M9 3H5v5M15 3h4v5M5 16v5h4M19 16v5h-4M3 12h2m3 0h2m3 0h2m3 0h3",
    "take": "M19 13V6L15 2H5v17h4M14 2v5h5M8 10h6M8 14h2M16 14v8m-4-4 4 4 4-4",
    "swap": "M3 8h17l-4-4m5 12H4l4 4",
    "grip": "M6 8h.1m5.9 0h.1m5.9 0h.1M6 15h.1m5.9 0h.1m5.9 0h.1",
    "addpage": "M19 11V6l-4-4H5v18h6M14 2v5h5M17 14v8m-4-4h8",
}


@lru_cache(maxsize=160)
def icon(name, color="#203754"):
    """普通、Retina 与高倍屏复用。缓存只含内建图标，不接收文档图。"""
    stroke = 3.5 if name in ("more", "grip", "drag") else 1.8
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{QColor(color).name()}" stroke-width="{stroke}" stroke-linecap="round" '
           f'stroke-linejoin="round"><path d="{PATHS[name]}"/></svg>')
    renderer = QSvgRenderer(svg.encode("ascii"))
    result = QIcon()
    for size in (16, 18, 20, 24, 32, 36, 40, 48, 60):
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor("transparent"))
        with QPainter(pixmap) as painter:
            renderer.render(painter)
        result.addPixmap(pixmap)
    return result
