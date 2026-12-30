# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Track the on-disk revision associated with a document preview."""

import os
from dataclasses import dataclass

from .export_transaction import ExportValidationError


@dataclass(frozen=True)
class SourceRevision:
    path: str
    identity: tuple[int, int, int, int, int]

    @classmethod
    def capture(cls, path):
        path = os.path.abspath(path)
        info = os.stat(path)
        return cls(path, (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))

    def verify(self):
        try:
            if self.capture(self.path) == self:
                return
        except OSError:
            pass
        raise ExportValidationError("原件在打开后已更新或无法访问。请重新打开文件并检查遮罩。")


@dataclass(frozen=True, repr=False)
class WorkingRevision:
    """转换或解密后的 Word 必须同时匹配用户选择的原件与预览副本。"""
    original: SourceRevision
    copy: SourceRevision

    def verify(self):
        self.original.verify()
        self.copy.verify()
