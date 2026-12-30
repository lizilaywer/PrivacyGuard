# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""在文档所属线程写入、验证并发布 PDF。这里不操作对话框。"""
from contextlib import nullcontext
from dataclasses import dataclass

import fitz

from .document_source import SourceRevision
from .export_transaction import ExportValidationError, save_verified_pdf
from .helpers_pdf import build_encrypt_save_kwargs
from .pdf_redaction import PdfRedaction
from .pdf_sanitize import prepare_pdf_output
from .pdf_structure import reachable_pdf_xrefs
from .pdf_workspace import apply_bookmarks, export_bookmarks


def _bookmarks(operation, *args):
    # cp_bookmark: 任一读写失败都中止。消息和日志不带标题。
    try:
        return operation(*args)
    except Exception as exc:
        raise ExportValidationError(
            "书签脱敏处理时出错，为防止泄漏未脱敏内容，导出已中止。\n"
            f"错误类型：{type(exc).__name__}\n"
            "可尝试关闭书签脱敏开关后重试，或检查 PDF 书签是否损坏。"
        ) from None


@dataclass(frozen=True, repr=False)
class PdfExportPlan:
    """一次导出只使用一套已确认的遮罩、书签、颜色和权限。不要序列化或记录到日志。"""

    document: fitz.Document
    revision: SourceRevision
    modified: bool
    auth_password: str
    open_password: str
    edit_password: str
    policy: str
    masks: dict
    fill: tuple
    bookmarks: list | None

    @classmethod
    def capture(cls, window, masks, policy):
        # cp39: 所见 RGB 归一化。masks 是已脱离工作台的独立快照。
        c = window.current_color
        return cls(
            document=window.doc, revision=window._source_revision, modified=window._pdf_modified,
            auth_password=window._pdf_auth_password, open_password=window.pdf_open_password,
            edit_password=window.pdf_edit_password, policy=policy, masks=masks,
            fill=(c.red() / 255.0, c.green() / 255.0, c.blue() / 255.0),
            bookmarks=None if policy == "raster" else _bookmarks(export_bookmarks, window, window.doc),
        )

    @property
    def protections(self):
        return "、".join(name for name, value in (
            ("打开密码", self.open_password), ("编辑密码", self.edit_password)
        ) if (value or "").strip())

    def _copy(self):
        self.revision.verify()
        if self.document.is_closed:
            raise ExportValidationError("原件已关闭，请重新打开文件并检查遮罩。")
        # cp40: 去水印、旋转等修改只在工作副本中。此处不重复压缩。
        if self.modified:
            return fitz.open(stream=self.document.tobytes(), filetype="pdf")
        return fitz.open(self.revision.path)

    def write(self, target, *, progress=None, confirm_warnings=None):
        """返回复核时为 None，写出成功时只返回不含原文的复查说明。"""
        with self._copy() as work:
            # cp114: 打开原件和加密成品是两套独立口令。
            if work.needs_pass and (not self.auth_password or work.authenticate(self.auth_password) <= 0):
                raise ExportValidationError(
                    "文档加密密码错误，无法保存脱敏结果。\n请重新打开文档并输入正确密码。"
                )
            reachable_pdf_xrefs(work)
            job = PdfRedaction(self.document, self.masks, self.fill, self.policy)
            if self.policy != "raster":
                job.apply_vector(work, progress)
                _bookmarks(apply_bookmarks, work, self.bookmarks)
            # cp72: AES-256 只作用于最终成品。v40.1.4 性能 #9，写出时仅清理压缩一次。
            options = dict(garbage=2, deflate=True, clean=True)
            options.update(build_encrypt_save_kwargs(self.open_password, self.edit_password))
            prepared = prepare_pdf_output(work, self.policy, progress=progress, redaction=job)
            with (nullcontext(work) if prepared is work else prepared) as output:
                checked = save_verified_pdf(
                    output, target, options, self.masks, self.revision.path, policy=self.policy,
                    source_revision=self.revision, confirm_text_warnings=confirm_warnings,
                    progress=progress, redaction=job,
                )
            return None if checked is None else job.report()
