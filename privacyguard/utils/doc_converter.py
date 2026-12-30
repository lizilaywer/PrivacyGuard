# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""
DOC -> DOCX 文档转换工具

v37.7.6: 从 main.py 提取为共享模块，消除 WordBatchReplaceWorker 和 MainWindow 之间的重复实现。
"""

import os
from contextlib import contextmanager
import platform
import shutil
import subprocess
import tempfile

from privacyguard.utils.exceptions import ConversionError
from privacyguard.utils.security import validate_safe_path


def resolve_soffice_cmd():
    """检测 LibreOffice 可执行文件路径（跨平台）。"""
    system = platform.system()
    if system == "Darwin":
        mac_path = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        if os.path.exists(mac_path):
            return mac_path
    elif system == "Windows":
        program_files = os.environ.get("ProgramFiles", "C:\\Program Files")
        program_files_x86 = os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")
        candidates = [
            os.path.join(program_files, "LibreOffice", "program", "soffice.exe"),
            os.path.join(program_files_x86, "LibreOffice", "program", "soffice.exe"),
        ]
        for candidate in candidates:
            if os.path.exists(candidate):
                return candidate
    if system == "Linux":
        # Linux 常见别名 libreoffice 一并探测，与 UI 侧判定口径保持一致
        return shutil.which("soffice") or shutil.which("libreoffice") or "soffice"
    return shutil.which("soffice") or "soffice"


@contextmanager
def _workspace(supplied, prefix="pgud_doc_convert_"):
    """P1-1: 成功时目录随结果转交，失败时立即回收自建目录。"""
    if supplied is not None:
        yield os.fspath(supplied)
        return
    from .temp_manager import _identity, _release_owned
    from .logger import get_logger
    directory = tempfile.mkdtemp(prefix=prefix)
    identity = _identity(os.lstat(directory))
    try:
        yield directory
    except BaseException:
        try:
            if not _release_owned(directory, identity, directory=True):
                get_logger(__name__).warning("转换目录已变化，未清理")
        except OSError as error:
            get_logger(__name__).warning("转换副本未清理 %s", type(error).__name__)
        raise


def convert_with_libreoffice(doc_path, temp_dir=None, max_retries=1, timeout=90):
    """使用 LibreOffice 将 .doc 转换为 .docx。

    Args:
        doc_path: 源 .doc 文件路径
        temp_dir: 临时目录（None 则自动创建）
        max_retries: 最大重试次数
        timeout: 单次转换超时秒数

    Returns:
        str: 转换后的 .docx 文件路径

    Raises:
        ConversionError: 转换失败时抛出
    """
    doc_path = os.fspath(doc_path)
    with _workspace(temp_dir) as temp_dir:
        # 将源文件复制到临时目录，确保路径为纯英文
        temp_doc_path = os.path.join(temp_dir, "source.doc")
        shutil.copy2(doc_path, temp_doc_path)

        # 安全验证
        is_safe, error_msg = validate_safe_path(temp_doc_path, allowed_extensions=['.doc'])
        if not is_safe:
            raise ConversionError("文件路径不安全", error_msg)
        is_safe, error_msg = validate_safe_path(temp_dir)
        if not is_safe:
            raise ConversionError("临时目录不安全", error_msg)

        soffice_cmd = resolve_soffice_cmd()
        base_name = os.path.splitext(os.path.basename(doc_path))[0]

        for attempt in range(max_retries + 1):
            try:
                cmd = [soffice_cmd, "--headless", "--convert-to", "docx",
                       "--outdir", temp_dir, temp_doc_path]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

                if result.returncode != 0:
                    stderr = result.stderr.strip() if result.stderr else "未知错误"
                    if attempt < max_retries:
                        continue
                    raise ConversionError("LibreOffice 转换失败", stderr)

                # 检查输出文件
                docx_path = os.path.join(temp_dir, "source.docx")
                if not os.path.exists(docx_path):
                    docx_path = os.path.join(temp_dir, f"{base_name}.docx")
                if not os.path.exists(docx_path):
                    raise ConversionError("转换失败", "未生成 .docx 输出文件")

                return docx_path

            except subprocess.TimeoutExpired:
                if attempt < max_retries:
                    continue
                raise ConversionError("转换超时", f"LibreOffice 在 {timeout} 秒内未响应")

            except ConversionError:
                raise

            except (OSError, IOError, RuntimeError, ValueError) as e:
                raise ConversionError(f"LibreOffice 转换出错: {e}", "请尝试在 Word 中手动另存为 .docx 格式")


def convert_with_antiword(doc_path, temp_dir=None):
    """使用 antiword 提取文本并创建 .docx。

    Args:
        doc_path: 源 .doc 文件路径
        temp_dir: 临时目录（None 则自动创建）

    Returns:
        str: 转换后的 .docx 文件路径

    Raises:
        ConversionError: 转换失败时抛出
    """
    from docx import Document as DocxDocument

    doc_path = os.fspath(doc_path)
    with _workspace(temp_dir, "pgud_doc_anti_") as temp_dir:
        # 安全验证
        is_safe, error_msg = validate_safe_path(doc_path, allowed_extensions=['.doc'])
        if not is_safe:
            raise ConversionError("文件路径不安全", error_msg)

        # 安全修复: 将源文件复制到临时目录的纯 ASCII 文件名下，
        # 再传给 antiword（与 LibreOffice 路径一致，避免非 ASCII 路径失败）
        temp_doc_path = os.path.join(temp_dir, "source.doc")
        shutil.copy2(doc_path, temp_doc_path)

        result = subprocess.run(["antiword", temp_doc_path], capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            stderr = result.stderr.strip() if result.stderr else "未知错误"
            raise ConversionError("antiword 转换失败", stderr)

        doc = DocxDocument()
        lines = result.stdout.splitlines()
        if not lines:
            doc.add_paragraph("")
        else:
            for line in lines:
                doc.add_paragraph(line)

        output_path = os.path.join(temp_dir, "source.docx")
        doc.save(output_path)
        return output_path


def convert_doc_to_docx(doc_path, temp_dir=None):
    """将 .doc 转换为 .docx（自动尝试 LibreOffice -> antiword）。

    Args:
        doc_path: 源 .doc 文件路径
        temp_dir: 共享临时目录（如果提供，调用方负责清理）

    Returns:
        tuple: (docx_path, temp_dir) — temp_dir 用于调用方后续清理

    Raises:
        ConversionError: 所有转换方式均失败时抛出
    """
    with _workspace(temp_dir) as directory:
        try:
            return convert_with_libreoffice(doc_path, temp_dir=directory), directory
        except (OSError, RuntimeError, ValueError, ConversionError, subprocess.SubprocessError) as first:
            try:
                return convert_with_antiword(doc_path, temp_dir=directory), directory
            except (OSError, RuntimeError, ValueError, ConversionError, subprocess.SubprocessError) as second:
                raise ConversionError(
                    "DOC 转换失败",
                    f"LibreOffice: {type(first).__name__}，antiword: {type(second).__name__}"
                ) from None
