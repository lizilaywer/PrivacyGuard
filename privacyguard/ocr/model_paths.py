# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Resolve the pinned offline OCR models without invoking any downloader."""

from pathlib import Path


def local_model_params():
    import rapidocr

    root = Path(rapidocr.__file__).resolve().parent / "models"
    models = {"Det": "PP-OCRv6_det_small.onnx",
              "Cls": "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
              "Rec": "PP-OCRv6_rec_small.onnx"}
    params = {}
    for task, name in models.items():
        path = root / name
        if not path.is_file():
            raise FileNotFoundError(f"Bundled OCR model missing: {name}")
        params[f"{task}.model_path"] = str(path)
    return params
