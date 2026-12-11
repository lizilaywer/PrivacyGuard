# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""给仓库里的代码文件加版权声明，或检查声明是否齐全。

用法（在仓库根目录）：
  python scripts/license_headers.py check   只检查：列出缺声明的文件，有缺失时退出码为 1
  python scripts/license_headers.py apply   给缺声明的文件补上，已有的不动

声明的内容取自 privacyguard/utils/license_notice.py。新建代码文件后运行一次 apply
即可。声明的插入位置在各文件自己的第一行内容之前：跳过 BOM、shebang、编码声明、
`<script` 标签和 `@charset`；文件其余的字节（包括换行符风格）原样保留。
"""

import codecs
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from privacyguard.utils.license_notice import NOTICE_LINES, has_required_notice, iter_source_files  # noqa: E402

_CODING_COOKIE = re.compile(rb"coding[:=]\s*([-_\w.]+)")


def header_bytes(suffix, eol):
    """按文件类型生成声明；声明后面空一行，与文件自己的内容隔开。"""
    if suffix == ".py":
        body = [f"# {line}".encode("utf-8") for line in NOTICE_LINES]
    else:
        body = [b"/*"] + [f" * {line}".encode("utf-8") for line in NOTICE_LINES] + [b" */"]
    return eol.join(body) + eol + eol


def insertion_offset(lines, suffix):
    """声明应当插入的字节位置：跟在必须排在文件最前面的那几行之后。"""
    offset = 0
    for index, line in enumerate(lines[:2] if suffix == ".py" else lines[:1]):
        stripped = line.strip()
        if index == 0 and stripped.startswith(b"#!"):
            pass
        elif suffix == ".py" and stripped.startswith(b"#") and _CODING_COOKIE.search(stripped):
            pass
        elif suffix == ".css" and stripped.lower().startswith(b"@charset"):
            pass
        elif suffix == ".js" and stripped.startswith(b"<script"):
            pass
        else:
            break
        offset += len(line)
    return offset


def line_ending(body):
    """文件第一个换行符的风格；没有换行符的文件按 LF 处理。"""
    first_break = body.find(b"\n")
    return b"\r\n" if first_break > 0 and body[first_break - 1:first_break] == b"\r" else b"\n"


def with_notice(data, suffix):
    """返回加上声明之后的新内容（字节）。"""
    bom = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
    body = data[len(bom):]
    offset = len(bom) + insertion_offset(body.splitlines(keepends=True), suffix)
    return data[:offset] + header_bytes(suffix, line_ending(body)) + data[offset:]


def say(text):
    """打印提示。命令行的编码写不出中文时（例如英文版 Windows 的 cp1252），退回到转义写法，不要崩溃。"""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "backslashreplace").decode("ascii"))


def process(root, apply):
    """检查（apply=False）或补齐（apply=True）。返回仍然缺声明的文件（相对路径）。"""
    root = Path(root)
    outstanding = []
    for path in iter_source_files(root):
        data = path.read_bytes()
        try:
            if has_required_notice(data.decode("utf-8")):
                continue
        except UnicodeDecodeError:
            say(f"[编码不是 UTF-8，需要手工处理] {path.relative_to(root)}")
            outstanding.append(path.relative_to(root))
            continue
        if not apply:
            outstanding.append(path.relative_to(root))
            continue
        path.write_bytes(with_notice(data, path.suffix))
        say(f"[已加声明] {path.relative_to(root)}")
    return outstanding


def main(argv):
    apply = argv[1:] == ["apply"]
    if argv[1:] not in ([], ["check"], ["apply"]):
        say(__doc__)
        return 2
    outstanding = process(ROOT, apply)
    if outstanding:
        say(f"\n有 {len(outstanding)} 个文件缺版权声明：" + "".join(f"\n  {path}" for path in outstanding))
        say("运行 python scripts/license_headers.py apply 可以补上。")
        return 1
    say("所有代码文件都带着版权声明。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
