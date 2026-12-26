# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""One orientation and pixel policy for dropped pictures and inserted pages."""
from io import BytesIO
from math import sqrt
from PIL import Image, ImageOps


def image_page(path):
    with Image.open(path) as source:
        if source.width * source.height > 48_000_000:
            raise ValueError("照片超过 4800 万像素，请缩小后再导入。")
        upright = ImageOps.exif_transpose(source)
        if "A" in upright.getbands() or "transparency" in upright.info:
            rgba = upright.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
        else:
            rgb = upright.convert("RGB")
        rgb.info.clear()
        buf = BytesIO()
        rgb.save(buf, format="PNG")
        # Keep the original image pixels. Limit the physical page size so that
        # a 2x OCR render will not expand a camera image to hundreds of MP.
        factor = min(1.0, sqrt(10_000_000 / (rgb.width * rgb.height)),
                     14400 / max(rgb.width, rgb.height))
        return buf.getvalue(), rgb.width * factor, rgb.height * factor
