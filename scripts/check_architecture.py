# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Check application growth and tracked file placement without importing the app."""
import argparse
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath

if __package__:
    from .release_inventory import private_input
else:
    from release_inventory import private_input

ROOT = Path(__file__).resolve().parents[1]
FILE_LIMIT = 500
FUNCTION_LIMIT = 100
DEFINITIONS = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def definitions(tree, prefix=""):
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, DEFINITIONS):
            name = prefix + node.name
            yield name, node
            yield from definitions(node, name + ".")
        else:
            yield from definitions(node, prefix)


def imports_main(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "main":
            return True
        if isinstance(node, ast.Import) and any(alias.name == "main" for alias in node.names):
            return True
    return False


def check_source(path, text, limits):
    tree = ast.parse(text, filename=path)
    length = len(text.splitlines())
    ceiling = limits["files"].get(path, FILE_LIMIT)
    if length > ceiling:
        yield f"{path}: {length} lines > {ceiling}, extract a cohesive responsibility"
    if path != "main.py" and imports_main(tree):
        yield f"{path}: import from main, pass inputs or use a shared module"
    permitted = set(limits["entry"])
    for name, node in definitions(tree):
        if path == "main.py" and name not in permitted:
            yield f"{path}:{node.lineno}: new definition {name}, use privacyguard/"
        if isinstance(node, ast.ClassDef):
            continue
        size = node.end_lineno - node.lineno + 1
        limit = limits["functions"].get(f"{path}:{name}", FUNCTION_LIMIT)
        if size > limit:
            yield f"{path}:{node.lineno}: {name} spans {size} lines > {limit}"


def placement(names, limits):
    # Report the category and count only. Filenames themselves can be confidential.
    for name in names:
        path = PurePosixPath(name.lower())
        if "/" not in name and name not in limits["root"]:
            yield "unexpected repository root file"
        elif name in limits["samples"]:
            continue
        elif (path.parts[0] in {"backups", "releases", "dist", "build", "logs"} or private_input(name)
              or path.suffix in {".xls", ".xlsx", ".p12", ".exe", ".dmg", ".zip", ".pyc"}):
            yield "local state, credentials or generated artifact"


def check_index(root, limits):
    if not (root / ".git").exists():
        yield "No Git index here. Run without --tracked in an exported source directory."
        return
    data = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    names = set(data.decode("utf-8", errors="surrogateescape").split("\0")) - {""}
    yield from placement(names, limits)
    for name, expected in limits["samples"].items():
        if name in names:
            blob = subprocess.check_output(["git", "cat-file", "blob", ":" + name], cwd=root)
            if hashlib.sha256(blob).hexdigest() != expected:
                yield "sample document changed, verify it contains only synthetic data"


def check(root, tracked=False):
    limits = json.loads((root / "scripts/architecture_limits.json").read_text("utf-8"))
    files = [root / "main.py", root / "theme.py", *sorted((root / "privacyguard").rglob("*.py"))]
    for file in files:
        yield from check_source(file.relative_to(root).as_posix(), file.read_text("utf-8-sig"), limits)
    if tracked:
        yield from check_index(root, limits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracked", action="store_true", help="also inspect Git index paths")
    failures = list(check(ROOT, parser.parse_args().tracked))
    if failures:
        for problem in dict.fromkeys(failures):
            print(problem.encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        print(f"Architecture check failed ({len(failures)}). See docs/AI_COLLABORATION.md.", file=sys.stderr)
        return 1
    print("Architecture check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
