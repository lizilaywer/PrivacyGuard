# Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
# SPDX-License-Identifier: GPL-3.0-only
# 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
# 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
# This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.

"""Bind preview elements to physical Word XML paragraphs on a private copy."""

from collections import Counter, defaultdict
from io import BytesIO
from pathlib import PurePosixPath
from types import SimpleNamespace
from zipfile import ZipFile

from bs4 import BeautifulSoup, NavigableString
from docx.oxml.ns import qn
from lxml import etree

from .html_sanitize import sanitize_preview_html
from .word_preview_extra import append_unmapped_blocks


def _marked_xml(doc, prefix, positions):
    # No edits to the live Word document, even if conversion is interrupted.
    root = etree.fromstring(doc.part.blob, etree.XMLParser(resolve_entities=False, no_network=True))
    for idx, paragraph in enumerate(root.iter(qn("w:p"))):
        if idx not in positions:
            continue
        marker = etree.Element(qn("w:bookmarkStart"))
        marker.set(qn("w:name"), prefix + str(idx))
        marker.set(qn("w:id"), str(1000000000 + idx))
        end = etree.Element(qn("w:bookmarkEnd"))
        end.set(qn("w:id"), marker.get(qn("w:id")))
        where = 1 if len(paragraph) and paragraph[0].tag == qn("w:pPr") else 0
        paragraph.insert(where, end)
        paragraph.insert(where, marker)
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)


def preview_html(doc, entries, prefix, convert_image):
    """Build a small XML-only DOCX for Mammoth. Use opaque image tickets.

    Image data already resides in the opened package. Copying every picture
    again can double peak RAM for large scanned documents. Only a genuine
    package image may supply a ticket. Never follow an external relationship.
    """
    import mammoth

    positions = {i for d in entries.values() for i, start, end in d.get("_positions", ()) if end > start}
    images = {}
    with BytesIO() as data:
        with ZipFile(data, "w") as archive:
            package = doc.part.package
            archive.writestr("_rels/.rels", package.rels.xml)
            types = etree.Element("Types", xmlns="http://schemas.openxmlformats.org/package/2006/content-types")
            for part in package.parts:
                name = str(part.partname).lstrip("/")
                etree.SubElement(types, "Override", PartName="/" + name, ContentType=part.content_type)
                if part is doc.part:
                    archive.writestr(name, _marked_xml(doc, prefix, positions))
                elif part.content_type.startswith("image/"):
                    ticket = (prefix + str(len(images))).encode("ascii")
                    images[ticket] = part
                    archive.writestr(name, ticket)
                elif name.lower().endswith(".xml"):
                    archive.writestr(name, part.blob)
                if part.rels:
                    path = PurePosixPath(name)
                    archive.writestr(str(path.parent / "_rels" / (path.name + ".rels")), part.rels.xml)
            archive.writestr("[Content_Types].xml", etree.tostring(types, encoding="UTF-8"))

        def image_file(image):
            try:
                with image.open() as stream:
                    part = images[stream.read(128)]
                return BytesIO(part.blob)
            except (OSError, ValueError, KeyError) as exc:
                raise ValueError("预览图片不可读取") from exc

        def convert(image):
            return convert_image(SimpleNamespace(content_type=image.content_type, open=lambda: image_file(image)))

        data.seek(0)
        result = mammoth.convert_to_html(
            data,
            convert_image=mammoth.images.img_element(convert),
            include_embedded_style_map=False,
            external_file_access=False,
        )
        return sanitize_preview_html(result.value)


def _paragraph_text(element):
    return "".join(
        str(node) if isinstance(node, NavigableString) else "\n"
        for node in element.descendants
        if isinstance(node, NavigableString) or node.name == "br"
    )


def bind_preview(html, blocks, prefix="", *, pictures=0):
    """Require one exact anchor AND an identical character stream per slice.

    Unrepresentable paragraphs are explicitly available in the supplemental
    list. Never pair different blocks merely because their text is identical.
    """
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(True):
        for field in ("data-key", "data-word-block", "data-start", "data-original-text", "data-pg-session"):
            tag.attrs.pop(field, None)
    if soup.body:
        soup.body["data-pg-session"] = prefix
    tags = ["p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre"]
    indexed = defaultdict(list)
    if prefix:
        for marker in soup.find_all("a", id=True):
            name = marker["id"]
            if name.startswith(prefix) and name[len(prefix) :].isdecimal():
                idx = int(name[len(prefix) :])
                container = marker.find_parent(tags)
                if container is not None:
                    indexed[idx].append(container)
                marker.decompose()
    else:
        # Unmarked snippets from the static HTML helper may be paired only
        # when both sides are unique. Real previews always have a session.
        counts = Counter(block["text"] for block in blocks.values())
        for tag in soup.find_all(tags):
            value = _paragraph_text(tag)
            if counts[value] == 1:
                indexed[value].append(tag)

    for key, info in blocks.items():
        value = info["text"]
        positions = info.get("_positions", ()) if prefix else [(value, 0, len(value))]
        candidates = []
        for idx, start, end in positions:
            if end <= start or not value[start:end].strip():
                continue
            group = indexed.get(idx, ())
            if len(group) != 1:
                break
            element = group[0]
            if (
                element.has_attr("data-key")
                or element.find(tags)
                or element.find_parent(attrs={"data-word-block": "1"})
                or _paragraph_text(element) != value[start:end]
            ):
                break
            candidates.append((element, start))
        else:
            for element, offset in candidates:
                element["data-key"] = key
                element["data-start"] = str(offset)
                element["data-word-block"] = "1"
    if pictures and soup.body:
        hint = soup.new_tag("div")
        hint["data-pg-caption"] = "images"
        hint.string = f"文档含 {pictures} 处图片，图片中的文字需另行处理。"
        soup.body.insert(0, hint)
    append_unmapped_blocks(soup, blocks)
    return str(soup)


def panel_marks(matches, replaced=False):
    """Only send display instructions, never raw Word data or HTML snippets."""
    result = []
    for match in matches:
        item = {
            k: match[k] for k in ("start", "end", "source", "rule_name", "manual_start", "manual_end") if k in match
        }
        if replaced:
            item["replacement"] = match.get("replacement", "[已脱敏]")
        result.append(item)
    return result
