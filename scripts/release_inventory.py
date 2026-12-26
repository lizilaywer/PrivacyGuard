# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Shared, build-time-only checks for the two portable distributions."""

import hashlib
from importlib import metadata
from pathlib import Path
import platform
import re


def private_input(path, *, allow_docx_template=False):
    """Only python-docx's original default template belongs in a release."""
    path = Path(path)
    name = path.name.casefold()
    if allow_docx_template and path.parts[-3:] == ("docx", "templates", "default.docx"):
        original = metadata.distribution("python-docx").locate_file("docx/templates/default.docx")
        if original.is_file() and original.stat().st_size == path.stat().st_size:
            return hashlib.sha256(original.read_bytes()).digest() != hashlib.sha256(path.read_bytes()).digest()
        return True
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
    for name in ("pip", "pyinstaller-hooks-contrib"):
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
