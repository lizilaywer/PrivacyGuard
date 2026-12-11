# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
PrivacyGuard 自定义异常类

v36.5: 模块化拆分，从 main.py 提取
"""


class PrivacyAppError(Exception):
    """应用基础异常"""

    def __init__(self, message, suggestion=None):
        super().__init__(message)
        self.suggestion = suggestion

    def user_message(self):
        """获取用户友好的错误消息"""
        msg = str(self)
        if self.suggestion:
            msg += f"\n\n建议：{self.suggestion}"
        return msg


class ConversionError(PrivacyAppError):
    """文件转换错误"""
    pass


class FileFormatError(PrivacyAppError):
    """文件格式错误"""
    pass


class SecurityError(PrivacyAppError):
    """安全错误"""
    pass


class MemoryLimitError(PrivacyAppError):
    """内存限制"""
    pass


class WorkerCancelledError(PrivacyAppError):
    """用户取消操作"""
    pass


class OCRInspectionError(RuntimeError):
    """An image could not be inspected; this is not a successful empty scan."""
