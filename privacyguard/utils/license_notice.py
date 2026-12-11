# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""许可与署名信息：全项目唯一来源。

项目按 GNU GPL 第 3 版（仅第 3 版）授权。为了与界面框架 PyQt6（GPL-3.0）和
PDF 引擎 PyMuPDF（AGPL-3.0）保持兼容，许可证不得改成 GPL 以外的许可；项目
自己的署名、来源与名称条款写在仓库根目录的 NOTICE，依据的是 GPL 第 7 条允许
附加的条款。

界面、打包脚本、源文件声明工具和守卫测试都从这里取值，不要在别处重复写。
"""

from pathlib import Path

COPYRIGHT_HOLDER = "汪立"
COPYRIGHT_YEAR = "2026"
PRODUCT_NAME = "PrivacyGuard 脱敏卫士"
LICENSE_SPDX = "GPL-3.0-only"
LICENSE_TITLE = "GNU General Public License v3.0"
REPO_URL = "https://github.com/lizilaywer/PrivacyGuard"
NOTICE_URL = REPO_URL + "/blob/main/NOTICE"
COPYRIGHT_LINE = f"Copyright (C) {COPYRIGHT_YEAR} {COPYRIGHT_HOLDER}"

# 写在每个源文件开头的声明（从上到下）；由 scripts/license_headers.py 加进文件
NOTICE_LINES = (
    f"{COPYRIGHT_LINE} · {PRODUCT_NAME}",
    f"SPDX-License-Identifier: {LICENSE_SPDX}",
    f"本文件是 {PRODUCT_NAME} 的组成部分，按 GNU GPL 第 3 版授权。",
    "附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。",
    f"This file is part of {PRODUCT_NAME}, licensed under {LICENSE_SPDX}; see NOTICE for additional terms.",
)
# 判断一个文件带没带声明所依据的两处标记
REQUIRED_MARKERS = (f"SPDX-License-Identifier: {LICENSE_SPDX}", COPYRIGHT_LINE)
# 声明必须出现在文件开头的这几行之内
NOTICE_SCAN_LINES = 16

# 需要带声明的代码：仓库根目录下这些文件和目录里，扩展名匹配的文件
SOURCE_ROOTS = ("main.py", "theme.py", "assets", "privacyguard", "tests", "scripts", "packaging")
SOURCE_SUFFIXES = (".py", ".js", ".css")


def has_required_notice(text):
    """文件开头是否带着完整的版权声明；两处标记缺一处或被改过，都算没有。"""
    head = " ".join(text.splitlines()[:NOTICE_SCAN_LINES])
    return all(marker in head for marker in REQUIRED_MARKERS)


def is_scratch(path):
    """本机的临时文件或目录，不进仓库，不参与检查。

    以单个下划线开头的目录都算（如 tests/_diag_out）；文件以单个下划线开头的也算，
    但 __init__.py 这类双下划线包着的名字是正式文件，不算。
    """
    path = Path(path)
    if any(part.startswith("_") for part in path.parts[:-1]):
        return True
    return path.name.startswith("_") and not (path.stem.startswith("__") and path.stem.endswith("__"))


def iter_source_files(root):
    """依次给出仓库里所有应当带版权声明的代码文件。"""
    root = Path(root)
    for entry in SOURCE_ROOTS:
        path = root / entry
        if path.is_file():
            yield path
        elif path.is_dir():
            for item in sorted(path.rglob("*")):
                if (item.is_file() and item.suffix in SOURCE_SUFFIXES
                        and not is_scratch(item.relative_to(root))):
                    yield item
