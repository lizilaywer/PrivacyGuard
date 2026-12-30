# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Word 预览纸张与对照标记。样式只含常量，无文档内容或外部资源。"""

PAPER = """
<style>
    html { background: #eaf0f7; padding: 20px 23px 42px; }
    html::-webkit-scrollbar { width: 10px; height: 10px; }
    html::-webkit-scrollbar-thumb { background: #b5c6da; border: 2px solid #eaf0f7; border-radius: 8px; }
    html::-webkit-scrollbar-thumb:hover { background: #7d99b8; }
    html > body {
        box-sizing: border-box; background: #fff; color: #182d49;
        max-width: 644px; min-height: max(835px, calc(100vh - 20px)); margin: 0 auto;
        padding: 46px min(9%, 58px); overflow-wrap: anywhere;
        box-shadow: 0 2px 8px #173c6810, 0 0 0 1px #dfe8f2;
        font: 17px/2.04 "Songti SC", "SimSun", "STSong", "PingFang SC", serif;
    }
    html > body h1 { font-size: 27px; text-align: center; margin: 0 auto 24px;
        line-height: 1.55; letter-spacing: .13em; }
    html > body p { margin: 0 0 9px; }
    p:empty { display: none; margin: 0; }
    [data-word-block] { white-space: pre-wrap; overflow-wrap: anywhere; }
    img { max-width: 100%; height: auto; }
    summary { cursor: pointer; font-size: .92em; color: #465673; }
    details { border-top: 1px solid #dde4ee; padding: 10px 0; }
    details small { display: block; margin: 10px 0 2px; color: #556682; }
    details p { margin: 0 0 4px; }
    [data-pg-caption="images"] { background: #fff6da; color: #795400;
        border-radius: 6px; font-size: .88em; padding: 6px 10px; margin-bottom: 12px; }
    table { border-collapse: collapse; width: 100%; margin: 10px 0; }
    td, th { border: 1px solid #cfdae7; padding: 6px; vertical-align: top; }
    mark { box-decoration-break: clone; -webkit-box-decoration-break: clone;
        border-radius: 3px; padding: 1px 0; }
    mark.ocr-highlight { color: #4d300a; background: #ffeac3; box-shadow: inset 0 -2px #db9435; }
    mark.manual-highlight { color: #8f2923; background: #ffe1de; cursor: pointer;
        box-shadow: 0 0 0 1px #d74940; }
    mark.manual-highlight:hover { box-shadow: 0 0 0 1px #cf322c, 0 0 4px #c71c1c77; }
    mark.replace-preview-highlight { color: #12376c; background: #d5e9ff; box-shadow: inset 0 -2px #507ec8; }
    mark[data-hl-filtered="1"] { background-color: transparent !important; color: inherit !important;
        box-shadow: none !important; border: none !important; padding: 0 !important; cursor: auto !important; }
    @media (max-width: 575px) {
        html { padding: 16px 10px 32px; }
        html > body { padding: 32px 7%; font-size: 15px; }
        html > body h1 { font-size: 24px; }
    }
</style>
"""


def add_rule_markers(original, replaced):
    """复用右栏已解析区间，在左栏补标规则，不重复跑正则，不发送替换值。

    左栏手选标记保留原始可撤销区间。右侧发生规则重叠合并时仅为缺口补色。
    两侧数据均由 merge_ranges 按起点排序且内部无交集。
    """
    for key, ranges in replaced.items():
        left = original[key]
        extra = []
        pos = 0
        for hit in ranges:
            if hit["source"] != "rule":
                continue
            start, end = hit["start"], hit["end"]
            while pos < len(left) and left[pos]["end"] <= start:
                pos += 1
            while pos < len(left) and left[pos]["start"] < end:
                if left[pos]["start"] > start:
                    extra.append((start, left[pos]["start"]))
                start = max(start, left[pos]["end"])
                pos += 1
            if start < end:
                extra.append((start, end))
        if extra:
            left.extend({"start": a, "end": b, "source": "rule", "rule_name": "规则替换"}
                        for a, b in extra)
            left.sort(key=lambda entry: entry["start"])
