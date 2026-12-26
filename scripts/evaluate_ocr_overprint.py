# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Reproduce the Windows 63-page synthetic OCR + PDF output check, in memory.

The letter shapes are independent of the detected boxes. The masks for the
target and adjacent text are drawn separately before the stamp and JPEG.
All names and numbers are fixture strings. No user documents are opened.
"""

import io
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from privacyguard.utils.helpers_pdf import _hit_rect
from privacyguard.utils.helpers_word_rules import build_targeted_keyword_rules
from privacyguard.utils.pdf_redaction import PdfRedaction
from privacyguard.workers.ocr_worker import OCRWorker


FAMILIES = [
    (
        ("msyh.ttc", "simkai.ttf", "simsun.ttc"),
        (16, 25, 34),
        (-2.7, 0.7),
        [
            ("原告", "刘德华", "因本案委托代理人出庭。"),
            ("当事人：", "顾予宁", "。被告出庭。"),
            ("签订时间为", "2025年", "三月二日。"),
            ("联系方式：", "13800001234", "（仅供测试）"),
            ("证人", "顾予宁", "当庭陈述。"),
            ("家庭电话 ", "13800001234", "，法院核对。"),
            ("日期：", "2025年", "。双方签名。"),
            ("送达人：", "刘德华", "，签收人：李某。"),
        ],
    ),
    (
        ("Deng.ttf", "simfang.ttf", "simhei.ttf", "msyhbd.ttc"),
        (19, 23, 31),
        (1.65, -1.24),
        [
            ("被告人：", "沈文溪", "；到场记录。"),
            ("户号", "11101010202", "，本人签名已核对。"),
            ("协议履行至", "2026年", "十一月二日。"),
            ("联系人：张女士（电话", "13922221111", "），已签字。"),
            ("沪上居民", "何思远", "于当日签收。"),
            ("章程编号：", "23388111", "，附件清单另列。"),
            ("本院于", "1991年", "左右正式挂牌。"),
            ("被告人：", "沈文溪", "，核对完毕。"),
        ],
    ),
]

SIZE = (960, 560)


def pages():
    for family, (fonts, sizes, angles, rows) in enumerate(FAMILIES):
        for name in fonts:
            for size in sizes:
                face = ImageFont.truetype(str(Path(os.environ["WINDIR"]) / "Fonts" / name), size)
                for kind, angle in zip(("plain", "sloped", "stamped"), (0, *angles)):
                    yield family, rows, face, kind, angle


def sample(family, rows, face, kind, angle):
    image = Image.new("RGB", SIZE, "white")
    targets = Image.new("L", SIZE, 0)
    neighbors = Image.new("L", SIZE, 0)
    canvas = ImageDraw.Draw(image)
    for i, parts in enumerate(rows):
        x = 78 + (i % 3) * 31 if family else 120 + (i % 3) * 26
        y = 30 + i * 65 if family else 27 + i * 64
        for index, value in enumerate(parts):
            canvas.text((x, y), value, font=face, fill="black")
            ImageDraw.Draw(targets if index == 1 else neighbors).text((x, y), value, font=face, fill=255)
            x += canvas.textlength(value, font=face)
    if kind == "stamped":
        overlay = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        red = ImageDraw.Draw(overlay)
        c = (140 if family else 120) + face.size * 4
        red.ellipse([c - 75, 88, c + 83, 246], outline=(210, 33, 19, 184), width=5)
        red.text((c - 56, 150), "样本试样" if family else "样本专用", fill=(209, 30, 20, 160), font=face)
        image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    if angle:

        def rotated(pic, background):
            return pic.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=background)

        image = rotated(image, "white")
        targets = rotated(targets, 0)
        neighbors = rotated(neighbors, 0)
    data = io.BytesIO()
    image.save(data, format="JPEG", quality=76 if kind == "stamped" else 93)
    return data.getvalue(), np.asarray(targets) >= 128, np.asarray(neighbors) >= 128


def compare(page, detections, targets, neighbors, stats):
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False)
    gray = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    covered = np.zeros_like(targets, dtype=bool)
    for item in detections:
        rect = _hit_rect(item)
        x, y = math.floor(2 * rect.left() + 1e-4), math.floor(2 * rect.top() + 1e-4)
        x1, y1 = math.ceil(2 * rect.right() - 1e-4), math.ceil(2 * rect.bottom() - 1e-4)
        if not (0 <= x < x1 <= pix.width and 0 <= y < y1 <= pix.height):
            raise ValueError("invalid mask bounds")
        covered[y:y1, x:x1] = True
        stats["nonblack_interiors"] += int(np.any(gray[y + 2 : y1 - 2, x + 2 : x1 - 2] > 5))
    # The fixture uses eight widely spaced rows per page, at most one term on each.
    stats["positions"] += 8
    stats["boxes"] += len(detections)
    missing = targets & ~covered
    adjacent = neighbors & covered
    stats["outside"] += sum(int(part.any()) for part in np.split(missing, 8))
    stats["visible_dark_outside"] += int((missing & (gray < 128)).sum())
    stats["adjacent_rows"] += sum(int(part.any()) for part in np.split(adjacent, 8))
    stats["adjacent_pixels"] += int(adjacent.sum())


def run():
    if sys.platform != "win32":
        raise SystemExit("This fixture needs Windows fonts.")
    terms = set()
    with fitz.open() as doc:
        for data in pages():
            terms.update(row[1] for row in data[1])
            image, _, _ = sample(*data)
            page = doc.new_page(width=SIZE[0] / 2, height=SIZE[1] / 2)
            page.insert_image(page.rect, stream=image)
        raw = doc.tobytes(deflate=True, garbage=4)
    rules = build_targeted_keyword_rules(sorted(terms), "")
    worker = OCRWorker("", [], False, "", 2, 0, 0, custom_keyword_rules=rules, pdf_bytes=raw)
    masks = {}
    errors = []
    worker.page_result_signal.connect(lambda i, hits: masks.update({i: {"ocr": hits, "manual": []}}))
    worker.page_issue_signal.connect(lambda i, _: errors.append(i))
    worker.error_signal.connect(lambda _: errors.append(-1))
    worker.run()
    with fitz.open(stream=raw, filetype="pdf") as src, fitz.open(stream=raw, filetype="pdf") as result:
        if errors or len(masks) != len(src):
            raise RuntimeError("incomplete scan")
        PdfRedaction(src, masks, (0, 0, 0), "preserve").apply_vector(result)
        exported = result.tobytes(garbage=4, deflate=True)
    stats = Counter()
    with fitz.open(stream=exported, filetype="pdf") as reopened:
        for page, data in zip(reopened, pages(), strict=True):
            _, targets, neighbors = sample(*data)
            compare(page, masks[page.number]["ocr"], targets, neighbors, stats)
    print(json.dumps(dict(stats), sort_keys=True))
    # A whole-page rectangle could cover every target while destroying the text.
    return (
        stats["positions"] == stats["boxes"] == 504
        and not stats["outside"]
        and not stats["nonblack_interiors"]
        and stats["adjacent_pixels"] <= 50
    )


if __name__ == "__main__":
    raise SystemExit(not run())
