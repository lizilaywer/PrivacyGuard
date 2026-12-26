# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Expose Word blocks omitted by the layout converter in a compact section."""
def append_unmapped_blocks(soup, text_blocks):
    mapped = {node.get("data-key") for node in soup.find_all(attrs={"data-key": True})}
    missing = [(key, info) for key, info in text_blocks.items()
               if key not in mapped and info.get("text", "").strip()]
    if not missing:
        return
    # Keep structural/hidden content visible. Collapse only the usually long
    # document-properties list until a match is shown or selected.
    for properties, title in ((False, "附加内容与隐藏文字"), (True, "文档属性")):
        subset = [(key, info) for key, info in missing
                  if key.startswith("xml:/docProps/") == properties]
        if not subset:
            continue
        panel = soup.new_tag("details")
        if not properties:
            panel["open"] = ""
        summary = soup.new_tag("summary")
        summary.string = f"{title}（{len(subset)} 块，纳入文字扫描）"
        panel.append(summary)
        last = None
        for key, info in subset:
            label = info.get("label", "附加内容")
            if label != last:
                caption = soup.new_tag("small")
                caption["data-pg-caption"] = "1"
                caption.string = {"core.xml": "基本属性", "app.xml": "应用属性",
                                  "custom.xml": "自定义属性"}.get(label, label)
                panel.append(caption)
                last = label
            item = soup.new_tag("p")
            item["data-key"] = key
            item["data-start"] = "0"
            item["data-word-block"] = "1"
            item.string = info["text"]
            panel.append(item)
        (soup.body or soup).append(panel)


def locate_block(key, offset=0):
    """Pick the correct paragraph even when a cell holds several paragraphs."""
    import json
    return f"""
        (() => {{
            const elements = Array.from(document.querySelectorAll('[data-word-block="1"]'));
            const match = elements.filter(el => el.dataset.key === {json.dumps(str(key))}
                && Number(el.dataset.start || 0) <= {int(offset)});
            const el = match[match.length - 1];
            if (!el) return;
            const panel = el.closest('details');
            if (panel) panel.open = true;
            el.scrollIntoView({{behavior: 'smooth', block: 'center'}});
            el.animate([{{backgroundColor:'#FFE066'}}, {{backgroundColor:'transparent'}}], 1500);
        }})();
    """


def replaced_preview_base(html):
    """Do not present unbound layout text as if it were the edited output.

    Its canonical XML blocks are available in the supplemental section. Leave
    the original pane and pictures intact, clearly redirect only unbound text.
    """
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    for text in list((soup.body or soup).find_all(string=True)):
        if not text.strip() or not any(char.isalnum() for char in text):
            continue
        parent = text.parent
        if parent.name in ("style", "script", "summary", "title"):
            continue
        if parent.has_attr("data-pg-caption") or parent.get("data-key") or parent.find_parent(attrs={"data-key": True}):
            continue
        text.replace_with("［请在下方附加内容中复核此段］")
    if soup.body:
        soup.body["data-pg-readonly"] = "1"
    return str(soup)
