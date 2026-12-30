# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Shared, build-time-only checks for the two portable distributions."""

import base64
import hashlib
from importlib import metadata
from pathlib import Path
import platform
import re


_STANDARD_DATA = {
    "docx/templates/default.docx": "python-docx",
    "certifi/cacert.pem": "certifi",
}


def _installed_resource(path, relative):
    """Require the wheel RECORD digest, the installed file and the packaged bytes to agree."""
    try:
        package = metadata.distribution(_STANDARD_DATA[relative])
        stored = next(f for f in package.files or () if f.as_posix() == relative)
        original = package.locate_file(stored)
        if (
            not stored.hash
            or stored.hash.mode != "sha256"
            or not original.is_file()
            or path.is_symlink()
            or original.is_symlink()
            or path.stat().st_size != original.stat().st_size
        ):
            return False
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").digest()
        with original.open("rb") as handle:
            if digest != hashlib.file_digest(handle, "sha256").digest():
                return False
        return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=") == stored.hash.value
    except (metadata.PackageNotFoundError, OSError, StopIteration, ValueError):
        return False


def private_input(path, *, bundle_resources=None):
    """Permit two vendor resources only in their exact installed bundle locations."""
    path = Path(path)
    name = path.name.casefold()
    if bundle_resources is not None and name in {"cacert.pem", "default.docx"}:
        try:
            relative = path.relative_to(bundle_resources).as_posix()
        except ValueError:
            return True
        return relative not in _STANDARD_DATA or not _installed_resource(path, relative)
    if name == "config.json.template":
        return False
    return (
        name.startswith(("config.json", ".env", ".pg-export-", ".pgdraft-", "pgundo_"))
        or name.endswith(
            (
                ".doc",
                ".docx",
                ".docm",
                ".pdf",
                ".pdfsnap",
                ".pgdraft",
                ".pgdraft.json",
                ".pgreview.json",
                ".log",
                ".bak",
                ".dmp",
                ".pfx",
                ".pem",
                ".key",
            )
        )
        or bool(re.fullmatch(r".*\.log\.\d+", name))
    )


def runtime_assets(root):
    """PyInstaller inputs for the UI only. Exclude website captures and design sources."""
    root = Path(root).resolve()
    assets = root / "assets"
    paths = [
        assets / name
        for name in (
            "check_white.svg",
            "wx_qrcode.png",
            "donate_qrcode.png",
            "js/word_preview_interactive.js",
            "logo/export/256/logo_default_256.png",
        )
    ]
    for group in ("branding/v38", "icons"):
        icons = sorted((assets / group).glob("*.svg"))
        if not icons:
            raise ValueError(f"Missing application icons: {group}")
        paths.extend(icons)
    for path in paths:
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing or unsafe UI resource: {path.relative_to(root)}")
    return [(str(p), p.relative_to(root).parent.as_posix()) for p in paths]


def build_inventory(root):
    """Collect versions only. Never include absolute paths or local package URLs."""
    from packaging.requirements import Requirement

    versions = {}
    differing = []
    for filename in ("requirements.txt", "requirements-dev.txt"):
        for line in (root / filename).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            requirement = Requirement(line)
            if requirement.marker and not requirement.marker.evaluate():
                continue
            try:
                current = metadata.version(requirement.name)
            except metadata.PackageNotFoundError:
                current = None
            versions[requirement.name] = current
            if current is None or current not in requirement.specifier:
                differing.append(requirement.name)
    for name in ("pip", "pyinstaller-hooks-contrib", "certifi"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return {
        "python": platform.python_version(),
        "system": platform.system(),
        "architecture": platform.machine(),
        "versions": versions,
        "mismatches": differing,
    }


# These checks exercise the shipped program with its GUI on both platforms.
REQUIRED_CHECKS = frozenset({
    "xml", "decimal", "docx_image_preview_and_replace", "pdf_vector_region_security",
    "isolated_regex_worker", "verified_word_and_pixel_pdf_exports", "verified_source_covers",
    "sparse_pdf_export_and_broken_reference_guard", "reviewed_source_and_destination_guard",
    "position_scoped_financial_candidates", "literal_phrase_and_export_warning_choice",
    "offline_ocr_real_inference", "scanned_keyword_wrap_confirmation", "sideways_scan_and_export",
    "watermark_prompt_undo_and_export", "watermark_reread_preview_and_export",
    "ink_review_and_vector_export",
    "version_resource",
    "wrapped_pdf_review_undo_and_encrypted_export", "wrapped_word_table_and_soft_break_export",
    "pdf_preview_navigation", "scan_completion_and_export", "mainwindow_and_docx_open_close",
    "word_preview_lazy_reopen",
})


def verify_smoke_result(report, version, returncode=0):
    """Fail closed and log only known check names, never paths or raw errors."""
    if not isinstance(report, dict):
        raise RuntimeError("Frozen self-test failed (invalid report)")
    checks = report.get("checks")
    if not isinstance(checks, dict):
        checks = {}
    missing = sorted(name for name in REQUIRED_CHECKS if checks.get(name) is not True)
    if (returncode or report.get("status") != "ok" or report.get("version") != version
            or missing or not all(v is True for v in checks.values())):
        error = str(report.get("error", ""))
        stage = next((state for state in ("page not ready", "missing image", "waiting for image response",
                                         "image incomplete or wrong size")
                      if error == f"AssertionError: Word preview self-test failed: {state}"), None)
        detail = f"Word preview: {stage}" if stage else f"missing or failed: {', '.join(missing) or 'none'}"
        # Only expose allowlisted categories. Never echo errors, filenames or rule contents.
        detail = {
            "RuleBudgetError: 规则处理进程无法启动，文件未导出。": "regex worker startup",
            "RuleBudgetError: 规则处理进程未就绪，文件未导出。": "regex worker handshake",
            "RuleBudgetError: 这条正则执行过慢，已停止；文件未按不完整结果导出。请改用精确词或简化正则。":
                "regex worker deadline",
            "AssertionError: Isolated regex process failed": "regex worker result",
        }.get(error, detail)
        raise RuntimeError(f"Frozen self-test failed (exit {returncode}, {detail}); no release archive created")


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Check a portable application's smoke report.")
    parser.add_argument("report", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    verify_smoke_result(json.loads(args.report.read_text(encoding="utf-8")), args.version)
