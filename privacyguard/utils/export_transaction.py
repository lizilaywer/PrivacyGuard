# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Write, reopen and verify exports before replacing a user's destination.

Temporary files stay in the destination directory (same filesystem, mode 0600).
There is deliberately no delete-first or non-atomic copy fallback.
"""

import os
import stat
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


class ExportValidationError(RuntimeError):
    """A candidate output failed a specific check; it must not be published."""


def _file_identity(path):
    try:
        info = os.stat(path, follow_symlinks=False)
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    except FileNotFoundError:
        return None


class _PdfStream:
    """只提供流接口。PyMuPDF 遇到 .name 会重新按路径创建文件。"""

    def __init__(self, handle):
        self.seek = handle.seek
        self.tell = handle.tell
        self.truncate = handle.truncate
        self.write = handle.write


@contextmanager
def _reserved_file(path, reservation):
    """PDF 和 Word 共用已核对的文件句柄。图片合并也可独占新建。"""
    mode = "x+b" if reservation is None else "r+b"
    with open(path, mode) as handle:
        info = os.fstat(handle.fileno())
        key = info.st_dev, info.st_ino
        if (not stat.S_ISREG(info.st_mode) or info.st_size or info.st_nlink > 1
                or (reservation is not None and key != reservation)
                or (_file_identity(path) or ())[:2] != key):
            raise ExportValidationError("临时文件已改变，请重新导出。")
        yield handle
    if (_file_identity(path) or ())[:2] != key:
        raise ExportValidationError("临时文件已改变，请重新导出。")


def write_pdf_file(document, path, reservation, **options):
    with _reserved_file(path, reservation) as handle:
        document.save(_PdfStream(handle), **options)


class AtomicExport:
    """An output transaction; commit is explicit and must follow validation."""

    def __init__(self, destination, source_path=None):
        self.destination = Path(os.path.abspath(os.fspath(destination)))
        self.source_path = source_path
        self.path = None
        self._original_identity = None
        self._parent_identity = None
        self.reservation = None

    def _check_source(self):
        if not self.source_path:
            return
        target = os.path.realpath(self.destination)
        sources = self.source_path if isinstance(self.source_path, (list, tuple)) else [self.source_path]
        for candidate in sources:
            if not candidate:
                continue
            source = os.path.realpath(candidate)
            same = os.path.normcase(source) == os.path.normcase(target)
            if not same and os.path.exists(source) and self.destination.exists():
                same = os.path.samefile(source, self.destination)
            if same:
                raise ExportValidationError("请另存为新文件，保留原始文档。")

    def __enter__(self):
        self._check_source()
        if self.destination.is_symlink():
            raise ExportValidationError("导出目标是链接，请选择一个普通文件路径。")
        info = self.destination.parent.stat()
        self._parent_identity = info.st_dev, info.st_ino
        self._original_identity = _file_identity(self.destination)
        fd, name = tempfile.mkstemp(prefix=".pg-export-", suffix=self.destination.suffix,
                                    dir=self.destination.parent)
        try:
            info = os.fstat(fd)
            self.reservation = info.st_dev, info.st_ino
        finally:
            os.close(fd)
        self.path = Path(name)
        return self

    def _verify_target(self):
        self._check_source()
        if (_file_identity(self.path) or ())[:2] != self.reservation:
            raise ExportValidationError("临时文件已改变，请重新导出。")
        info = self.destination.parent.stat()
        if (info.st_dev, info.st_ino) != self._parent_identity:
            raise ExportValidationError("导出文件夹已改变，请重新选择保存位置。")
        if _file_identity(self.destination) != self._original_identity:
            raise ExportValidationError("目标文件刚被其他程序修改，请重新保存。")

    def commit(self, *, source_revision=None, verified_identity=None):
        """Allow transient Windows locks without relaxing any identity check."""
        self._verify_target()
        identity = verified_identity or _file_identity(self.path)
        with self.path.open("r+b") as handle:
            os.fsync(handle.fileno())
        attempts = (0, .025, .06, .12)
        for attempt, delay in enumerate(attempts, start=1):
            if delay:
                time.sleep(delay)
                if source_revision is not None:
                    source_revision.verify()
            self._verify_target()
            if _file_identity(self.path) != identity:
                raise ExportValidationError("临时导出结果已改变，请重新导出。")
            try:
                os.replace(self.path, self.destination)
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == len(attempts):
                    raise
            else:
                self.path = None
                return

    def __exit__(self, *_args):
        if self.path is not None:
            try:
                if (_file_identity(self.path) or ())[:2] == self.reservation:
                    self.path.unlink(missing_ok=True)
            except OSError:
                pass  # retain restrictive mode on an occupied temporary file


def save_report_copy(document, text, *, extraction=False):
    """A report has no overwrite dialog. Reserve a new name exclusively."""
    source = Path(document)
    kind = "提取报告" if extraction else "脱敏报告"
    for n in range(1, 10001):
        suffix = "" if n == 1 else f" ({n})"
        target = source.with_name(f"{source.stem}_{kind}{suffix}.txt")
        try:
            fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as report:
            report.write(text)
            report.flush()
            os.fsync(report.fileno())
        return target
    raise FileExistsError("同名报告过多，请换一个文件名保存。")


def save_verified_pdf(document, destination, save_kwargs, page_data, source_path=None, policy="preserve",
                      *, source_revision=None, confirm_text_warnings=None, progress=None, redaction=None):
    """Return verified mask count, or None when a user returns to review."""
    from .export_validation import verify_pdf_export

    with AtomicExport(destination, source_path) as output:
        if progress:
            progress("正在写入临时文件…")
        if redaction is not None:
            save_kwargs = dict(save_kwargs, clean=True, garbage=max(2, save_kwargs.get("garbage", 0)))
        write_pdf_file(document, output.path, output.reservation, **save_kwargs)
        verified_identity = _file_identity(output.path)
        warning_pages = [] if confirm_text_warnings is not None else None
        checked = verify_pdf_export(output.path, document, page_data, save_kwargs,
                                    text_warning_pages=warning_pages, progress=progress,
                                    redaction=redaction, raster=policy == "raster")
        if policy != "preserve":
            import fitz
            from .pdf_sanitize import verify_pdf_policy
            with fitz.open(output.path) as saved:
                password = save_kwargs.get("owner_pw") or save_kwargs.get("user_pw")
                if password and saved.authenticate(password) <= 0:
                    raise ExportValidationError("无法认证并复查导出文件。")
                verify_pdf_policy(saved, policy)
        if redaction is not None:
            warning_pages = redaction.warnings(warning_pages or ())
        if warning_pages:
            if confirm_text_warnings is None:
                raise ExportValidationError("导出后存在文字或遮罩疑点，请复核后再保存。")
            if not confirm_text_warnings(warning_pages if redaction is not None else tuple(warning_pages)):
                return None
        if _file_identity(output.path) != verified_identity:
            raise ExportValidationError("临时导出结果已改变，请重新导出。")
        if source_revision is not None:
            source_revision.verify()
        output.commit(source_revision=source_revision, verified_identity=verified_identity)
        return checked


def save_verified_docx(document, destination, source_path=None, *, source_revision=None, new_file=False):
    """Reopen DOCX and compare every document part before atomic publication.

    This ensures the intended edited package was saved intact; it does not
    extend the set of Word parts supported by the redaction rules.
    """
    from .export_validation import verify_docx_export

    with AtomicExport(destination, source_path) as output:
        if new_file and output.destination.exists():
            raise ExportValidationError("输出文件已存在，未覆盖。请重新执行。")
        with _reserved_file(output.path, output.reservation) as handle:
            document.save(handle)
        verified_identity = _file_identity(output.path)
        checked = verify_docx_export(output.path, document)
        if _file_identity(output.path) != verified_identity:
            raise ExportValidationError("临时文件在核对期间发生变化，未保存。")
        if source_revision is not None:
            source_revision.verify()
        output.commit(source_revision=source_revision, verified_identity=verified_identity)
        return checked
