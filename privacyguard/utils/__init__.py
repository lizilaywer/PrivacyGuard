# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
PrivacyGuard 工具模块

v36.5: 模块化拆分
v37.0: 添加配置系统
v37.7.3: 修复 PyInstaller 打包时的相对导入问题
"""

# 使用绝对导入（修复 PyInstaller 打包问题）
from privacyguard.utils.exceptions import (
    PrivacyAppError,
    ConversionError,
    FileFormatError,
    SecurityError,
    MemoryLimitError,
    WorkerCancelledError
)

from privacyguard.utils.temp_manager import TempFileManager

from privacyguard.utils.security import validate_safe_path, resource_path

from privacyguard.utils.config import (
    ConfigManager,
    ConfigError,
    ConfigValidationError,
    ConfigNotFoundError,
    DEFAULT_CONFIG,
    get_config,
    get_config_value
)

# v37.8.11 P0-3: 统一日志框架
from privacyguard.utils.logger import init_logging, get_logger, is_initialized

__all__ = [
    # 异常类
    'PrivacyAppError',
    'ConversionError',
    'FileFormatError',
    'SecurityError',
    'MemoryLimitError',
    'WorkerCancelledError',
    # 配置相关
    'ConfigManager',
    'ConfigError',
    'ConfigValidationError',
    'ConfigNotFoundError',
    'DEFAULT_CONFIG',
    'get_config',
    'get_config_value',
    # 工具类
    'TempFileManager',
    # 工具函数
    'validate_safe_path',
    'resource_path',
    # 日志（v37.8.11 P0-3）
    'init_logging',
    'get_logger',
    'is_initialized',
]
