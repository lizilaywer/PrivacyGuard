# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Bounded, local PDF risk inventory. Counts never contain document text.

This is a conservative feature inventory, not a certificate that arbitrary PDF
objects contain no sensitive data. Pixel export is the object-isolation option.
"""
import re

from .export_transaction import ExportValidationError
from .pdf_structure import reachable_pdf_xrefs
from .pdf_bounds import cropped_page

LABELS = {
    "metadata": "文档属性", "xml": "XML 元数据", "attachments": "附件",
    "links": "链接", "annotations": "批注", "forms": "表单/签名域",
    "actions": "脚本或自动动作", "layers": "可选图层", "structure": "文档结构",
    "alternate": "独立替代文字",
    "crop": "裁边外可能有原文的页数",
    "objects": "多媒体/嵌入对象", "invisible": "不可见文字", "signatures": "数字签名",
}


def inventory_pdf(doc):
    counts = dict.fromkeys(LABELS, 0)
    xrefs = reachable_pdf_xrefs(doc)
    counts["metadata"] = int(doc.xref_get_key(-1, "Info")[0] != "null")
    counts["xml"] = int(bool(doc.get_xml_metadata()))
    counts["attachments"] = doc.embfile_count()
    counts["signatures"] = int(doc.get_sigflags() > 0)
    for page in doc:
        counts["crop"] += int(cropped_page(page))
        counts["links"] += len(page.get_links())
        counts["annotations"] += sum(1 for _ in page.annots())
        counts["forms"] += sum(1 for _ in page.widgets())
        counts["invisible"] += sum(
            1 for span in page.get_texttrace()
            if span.get("type") == 3 or span.get("opacity", 1) == 0)
    object_bytes = 0
    for xref in xrefs:
        obj = doc.xref_object(xref)
        object_bytes += len(obj)
        if object_bytes > 32 * 1024 * 1024:
            raise ExportValidationError("PDF 对象信息超过复查上限，请分册后重试。")
        for key, pattern in (
            ("actions", r"/(?:JavaScript|JS|OpenAction|AA|Launch|SubmitForm|ImportData)\b"),
            ("layers", r"/(?:OCG|OCMD|OCProperties)\b"),
            ("structure", r"/StructTreeRoot\b"),
            ("alternate", r"/(?:ActualText|Alt)\b"),
            ("objects", r"/(?:RichMedia|Movie|Sound|3D|Collection|AF|XFA)\b"),
        ):
            counts[key] += int(bool(re.search(pattern, obj)))
    return counts


def inventory_summary(counts):
    return "\n".join(f"{LABELS[key]}：{count}" for key, count in counts.items() if count) or "未发现清单内的附加部件。"
