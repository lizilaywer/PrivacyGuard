# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
PrivacyGuard 脱敏卫士

v36.5: 模块化重构版本
v37.7.3: 修复 PyInstaller 打包时的相对导入问题
"""

from importlib import import_module
from pathlib import Path


def _read_version():
    """从统一版本文件读取版本号，失败返回 0.0.0。

    version.txt 是版本号唯一来源，失败时不返回具体旧版本号避免误导。
    """
    version_file = Path(__file__).resolve().parent.parent / "version.txt"
    try:
        return version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"


__version__ = _read_version()
__app_name__ = "PrivacyGuard 脱敏卫士"

# 许可与署名信息（唯一来源见 privacyguard/utils/license_notice.py）
from privacyguard.utils.license_notice import COPYRIGHT_LINE, LICENSE_SPDX, NOTICE_URL

__license__ = LICENSE_SPDX
__copyright__ = COPYRIGHT_LINE
__notice_url__ = NOTICE_URL

# 导出工具模块（使用绝对导入，修复 PyInstaller 打包问题）
from privacyguard.utils import (
    PrivacyAppError,
    ConversionError,
    FileFormatError,
    SecurityError,
    MemoryLimitError,
    WorkerCancelledError,
    TempFileManager,
    validate_safe_path,
    resource_path,
)

__all__ = [
    '__version__',
    '__app_name__',
    # 异常类
    'PrivacyAppError',
    'ConversionError',
    'FileFormatError',
    'SecurityError',
    'MemoryLimitError',
    'WorkerCancelledError',
    # 工具类
    'TempFileManager',
    # 工具函数
    'validate_safe_path',
    'resource_path',
    # Workers
    'ImageMergeWorker',
    'OCRWorker',
    'WordWorker',
    # OCR 模块
    'OCREngineManager',
    'OCRResult',
    'CharInfo',
]

_LAZY_IMPORTS = {
    'ImageMergeWorker': ('privacyguard.workers', 'ImageMergeWorker'),
    'OCRWorker': ('privacyguard.workers', 'OCRWorker'),
    'WordWorker': ('privacyguard.workers', 'WordWorker'),
    'OCREngineManager': ('privacyguard.ocr', 'OCREngineManager'),
    'OCRResult': ('privacyguard.ocr', 'OCRResult'),
    'CharInfo': ('privacyguard.ocr', 'CharInfo'),
}


def __getattr__(name):
    if name not in _LAZY_IMPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    module_name, attr_name = _LAZY_IMPORTS[name]
    module = import_module(module_name)
    value = getattr(module, attr_name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
