#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""只读显示当前工作区、开发基线和最近一节项目状态。"""

from datetime import datetime
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def project_status(root):
    """Read only the newest STATUS entry, even when the file holds older releases."""
    lines = []
    with (root / "docs/current/STATUS.md").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.startswith("## "):
                if lines:
                    break
                lines.append(line)
            elif lines:
                lines.append(line)
    if not lines:
        raise ValueError("docs/current/STATUS.md 缺少当前状态")
    return "".join(lines).strip()


def git_summary(root):
    """Report the current repository only. A source archive can sit inside another repo."""
    if not (root / ".git").exists():
        raise ValueError("源码目录没有 Git 元数据，工作区状态未知")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", *args], cwd=root, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", timeout=15,
        ).strip()

    branch = git("branch", "--show-current") or "detached HEAD"
    head = git("rev-parse", "--short", "HEAD")
    status = git("status", "--porcelain", "--untracked-files=normal")
    tags = git("tag", "--sort=-v:refname").splitlines()[:3]
    # A local filename can itself contain confidential information.
    return branch, head, bool(status), tags


def main(root=ROOT):
    try:
        version = (root / "version.txt").read_text(encoding="utf-8-sig").strip()
        if not version:
            raise ValueError("version.txt 为空")
        print(f"PrivacyGuard {version}    {datetime.now():%Y-%m-%d %H:%M}")
        entry = root / "main.py"
        lines = len(entry.read_text(encoding="utf-8").splitlines())
        package = root / "privacyguard"
        if not package.is_dir():
            raise ValueError("缺少 privacyguard 目录")
        modules = sum(1 for p in package.rglob("*.py") if p.is_file())
        print(f"main.py 共 {lines:,} 行，{entry.stat().st_size / 1024:.1f} KiB")
        print(f"privacyguard/ 包含 {modules} 个 Python 文件")
        print(project_status(root))
        branch, head, dirty, tags = git_summary(root)
        print(f"Git {branch}  {head}    " + ("有未提交改动" if dirty else "工作区干净"))
        if tags:
            print("按版本排序的本地标签    " + ", ".join(tags))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"项目状态未能完整核实。{exc}", file=sys.stderr)
        return 1
    print("开发与交接请看 AGENTS.md、docs/AI_COLLABORATION.md 和 docs/current/HANDOFF.md")
    print("验证命令见 docs/guides/TESTING_GUIDE.md，打包前请查阅 docs/packaging/README.md")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main())
