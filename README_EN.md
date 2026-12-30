<div align="center">

![PrivacyGuard — redact before sharing](assets/showcase/banner.svg)

# PrivacyGuard

**Redact before you share. PDF and Word processing on your own desktop.**

Built by a practicing lawyer in China, with AI assistance, for everyday document workflows.

[![CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/release-v40.4.7-167d89)](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

[Website (Chinese)](https://lizilaywer.github.io/privacyguard-site/) · [中文](README.md) · [Downloads](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7-classic) · [Version history (Chinese)](https://lizilaywer.github.io/privacyguard-site/updates.html) · [Report an issue](https://github.com/lizilaywer/PrivacyGuard/issues) · [Contribute](CONTRIBUTING.md)

</div>

## Why it exists

Sharing case materials, preparing training documents, and using AI assistance often starts with removing personal information. PrivacyGuard combines automatic candidate detection, manual marking, review, and export in a desktop application. Core document processing uses local models and requires no cloud API key. Dependency installation, downloads, and user-triggered online feedback/help still use the network.

## See it in action

### v40.4.7 · Review a document, extract a section or join the remaining text

![PDF workspace with thumbnails and review panel](assets/showcase/pdf-v40.4.7.webp)

This branch ships the [Classic edition](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7-classic). It and the [default blue workspace](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7) use the same v40.4.7 recognition, redaction and export logic. Extract them into separate folders. The [original pre-redesign snapshot](https://github.com/lizilaywer/PrivacyGuard/tree/pre-ui-40.4.7) is archived for comparison and predates several interaction fixes.

| Extract original sections | Remove a band and check the join |
| --- | --- |
| ![Extraction preview](assets/showcase/extract-v40.4.7.webp) | ![Crop preview](assets/showcase/crop-v40.4.7.webp) |

**Extracted pages contain original content.** Workspace masks and export passwords do not carry over. In extraction mode, use **更多 → 导出主文档** to export the redacted main document. Reopen an extracted document to redact it separately.

### v40.4.6 · Check watermark copies beyond the page edge

Some PDFs repeat a name and license number beyond the visible page. Accept the opening prompt or use the toolbar to check the whole document. Verified copies outside the page are removed with the visible pattern.

| Opening prompt | After removal, with the table intact |
| --- | --- |
| ![Diagonal marks across a fictional list](assets/showcase/watermark-before-v40.4.6.png) | ![The same list with text and rules intact](assets/showcase/watermark-after-v40.4.6.png) |

The count shows 16 visible positions. The example contains 9 more outside the page. Review any pages flagged as uncertain. Names in the body still require redaction. Watermarks baked into scan pixels remain visible.

[Verification and limitations (Chinese)](docs/current/RELEASE_AUDIT_20261229_V4046.md)

### v40.4.5 · Review faint seals and signatures before sharing

The seal on the left has been redacted. The orange outline on the right marks a signature awaiting review. **Unconfirmed suggestions remain visible in the exported PDF.**

![Fictional form with a masked seal on the left and a signature enlarged for review on the right](assets/showcase/ink-review-v40.4.5.png)

Enable the PDF seal and signature/fingerprint rules, scan the document and select each suggestion. Check both ends of the signature, the rim of the seal and neighboring text. Confirm the area or exclude it and draw a better box. Check faint fingerprints and freehand notes manually.

Some earlier exports could retain vector paths under a mask. Reprocess sensitive originals with this version. If graphics cannot be separated safely, the app warns before converting affected pages to images. Text on those pages will no longer be selectable. [Verification notes in Chinese](docs/current/RELEASE_AUDIT_20261229_V4045.md)

### v40.4.4 · Check a missed amount on a watermarked scan

<table>
<tr>
<td width="190" align="center"><img src="assets/showcase/ocr-review-v40.4.4.png" width="168" alt="An orange outline around 5000 in a fictional scan"></td>
<td valign="middle">

**In this example the first scan missed “5000” on the last line.**

1. Run the usual scan or select a phrase and find it throughout the PDF.
2. Open the review panel and click **本页抗水印补查** to recheck this page.
3. Check that the orange box contains all four digits and leaves the adjacent currency unit visible. Click **确认** to apply it.

**Pending suggestions leave the original visible on export.** Check both parts of a wrapped phrase. Confirming the group masks both parts and writes one replacement. Marks embedded in the image stay intact.

[Sample results and limitations (Chinese)](docs/current/RELEASE_AUDIT_20261228_V4044.md)

</td>
</tr>
</table>

### v40.4.3 · Check for watermarks as you open a PDF

The first page appears before the app samples up to six pages locally. If it spots a likely watermark, choose **Yes** to check the whole file or keep reading. You can also start a full check from the toolbar.

| A prompt above the first page | The same page after removal |
| --- | --- |
| ![Fictional meeting minutes with a diagonal notice and a prompt](assets/showcase/watermark-open-v40.4.3.png) | ![The notice is gone and the three paragraphs remain](assets/showcase/watermark-result-v40.4.3.png) |

Removal changes a working copy and can be undone. The quick check uses no OCR and can miss pages. Marks baked into a scan stay in the image. Review text, stamps and masks before export. [Test notes in Chinese](docs/current/RELEASE_AUDIT_20261228_V4043.md)

### Find text on a sideways or upside-down scan

Enter the full keyword and start a scan. In this example, the second page is sideways. The two green outlines mark the same two matches in both views. **The review window shows the original words** so you can check exactly what each mask covers.

| Original orientation | Upright review |
| --- | --- |
| ![Two matches on a sideways page](assets/showcase/scan-original-v40.4.2.png) | ![The same two positions after turning the preview left](assets/showcase/scan-direction-v40.4.2.png) |

Close the preview to keep the page as it was. To change its orientation in the exported copy, rotate the current page or accept the suggested whole-page rotations. Check mixed layouts and faint print manually. Orange boxes need confirmation before export.

### Review a word split across two scanned lines

The Chinese word 提交 (“submit”) appears five times in this fictional document. Three occurrences fit on one line. For the other two, 提 ends one line and 交 starts the next. Enter `提交` as a custom keyword or select one complete occurrence and search the whole PDF.

![Three matches are masked. Two review cards show the end and beginning of adjacent lines.](assets/showcase/wrap-confirm-v40.4.1.png)

Check the orange outlines, then select **同时遮住这 2 处** to mask both pairs. With `提交|甲`, each occurrence gets one replacement. Choose **逐条复核** to decide separately. You can reopen the preview from the review panel. Only the matches shown on the cards are confirmed together.

[Illustrated update notes in Chinese](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-1)

### Check a name in context

Enter `顾予宁|某甲` as a custom keyword and run the scan. Choose individual review, inspect the highlighted fragments, then confirm once to mask both and print a single replacement. The similar name 顾予安 stays untouched. This Windows screenshot uses fictional content.

![Wrapped name and its two review regions in a fictional hearing record](assets/showcase/wrapped-review-v40.4.png)

Pending PDF matches remain unmasked until confirmed. Inspect columns, tables and page breaks manually. [Test scope and remaining limitations, in Chinese](docs/current/STATUS.md).

The following screenshots show v40.4.7 running from source on Windows with entirely fictional documents. On-screen masks are editing previews; export and inspect the resulting file before sharing.

![Home](assets/showcase/home-v40.4.7.webp)

| PDF scanning and manual review | Word comparison preview |
| --- | --- |
| ![PDF workbench](assets/showcase/pdf-v40.4.7.webp) | ![Word workbench](assets/showcase/word-v40.4.7.webp) |

[Watch the short demo on Bilibili](https://www.bilibili.com/video/BV1NPDYB4EP1)

## Features

- **Watermarked scans** can be rechecked one page at a time. Review the original image before accepting a suggestion.
- **PDF watermark removal** checks for separate text and watermark annotations. You can cancel, undo and redo the change.
- **Scan orientation** uses the existing local OCR models to read upright, sideways and inverted text. You can review page direction and undo rotations.
- **Wrapped keywords** can be previewed in pairs or reviewed individually. Pending matches stay visible in the exported PDF.
- **PDF redaction:** text-layer matching, scanned-page OCR, mixed-page image blocks, custom keywords, manual masks, colors, undo/redo, and export reports.
- **Rules:** phone numbers, identifiers, email addresses, bank cards, and other patterns; selected identifiers receive checksum validation. Chinese title-anchored name rules are optional and disabled by default. Seal/signature-fingerprint candidate detection needs review.
- **PDF organization:** page grids, rotation, insertion/deletion, vertical extraction/cropping, bookmarks and bookmark-title replacement.
- **PDF protection:** password-protected input and optional AES-256 open/edit passwords on export.
- **Word** supports exact and regex replacements, manual review, side-by-side previews, soft breaks within a paragraph, nested tables and headers/footers. Use shared or per-file rules in batch mode. Files without enabled rules are reported separately.
- **Utilities:** images to PDF, document search, recovery drafts, and trace cleanup.

## Get started

**[v40.4.7 release notes](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7)** · [Installation guide in Chinese](https://lizilaywer.github.io/privacyguard-site/download.html) · [Full changelog](CHANGELOG.md)

| Platform | Portable download | Checksum | Launch |
|---|---|---|---|
| Windows 10 / 11 x64 | [Windows ZIP](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-v40.4.7-Classic-Windows-Portable.zip) | [SHA-256](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-v40.4.7-Classic-Windows-Portable.zip.sha256) | Extract the folder and run `PrivacyGuard\PrivacyGuard.exe`. Unsigned. |
| Apple Silicon, macOS 14+ | [macOS ZIP](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-40.4.7-Classic-macOS-arm64-portable.zip) | [SHA-256](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-40.4.7-Classic-macOS-arm64-portable.zip.sha256) | Open `PrivacyGuard.app`. Ad-hoc signed, without Apple notarization. |

Python is bundled. Extract each release to a separate folder. To roll back, keep the originals, export your reviewed work and download [v40.4.6](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.6), [v40.4.5](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.5), [v40.4.4](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.4), [v40.4.3](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.3) or [v40.4.2 for Windows or macOS](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.2). [v40.4.1](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.1) and [v40.4.0](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0) remain available as well. Earlier v40.3.7 builds for [Windows](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.3.7-windows) and [macOS](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.3.7) are also available. **The historical v40.2.3 Windows artifact must not be distributed.**

### Run from source (64-bit Python 3.11)

```powershell
# Windows / PowerShell
git clone https://github.com/lizilaywer/PrivacyGuard.git
cd PrivacyGuard
py -3.11 -m venv venv_win
.\venv_win\Scripts\python.exe -m pip install -r requirements.txt
.\venv_win\Scripts\python.exe main.py
```

```bash
# macOS
python3.11 -m venv venv_macos_release
./venv_macos_release/bin/python3 -m pip install -r requirements.txt
./venv_macos_release/bin/python3 main.py
```

Prefer `.docx`. Legacy `.doc` requires external conversion tools, with environment-dependent formatting. See [packaging documentation](docs/packaging/README.md).

## Review before sharing

1. Open a document and select the rules relevant to your task.
2. Scan for candidates and add manual markings.
3. Review every page, headers/footers, and bookmarks.
4. Export a new file, reopen it, and inspect the result.

Extracted PDFs contain source content without the current masks or output passwords. Reopen the extracted file and apply redaction and password settings separately.

## Known limitations

- Word scan/write/batch now share a content map covering hyperlink text/targets, nested tables, notes, textboxes, comments, revision/hidden/field text and properties. Arbitrary Office extensions, image pixels, embedded objects/macros, data bindings and external resources still need separate review. Word export does not re-encrypt the document.
- PDF export explicitly offers layout preservation, supported hidden-component cleanup and pixel-only reconstruction. Complex cleanup is blocked; pixel output loses selectable text, bookmarks, form values and signatures. It cannot detect unselected sensitive content.
- Mixed-page search now inspects image blocks and binds its bounded session cache to document/model versions. Optional width/digit-separator search and current-page OCR/QR inspection produce manual candidates, not automatic clearance.
- Drafts, undo snapshots and decrypted working files may contain original content. Protected PDF structural snapshots retain encryption. Protect the local profile and review temporary files when finished.
- OCR and rule detection can miss or incorrectly mark content. Chinese name rules are not general-purpose NER. Word replacement regex uses a bounded subprocess; other legacy custom scan regex is outside that protection. Default OCR models/dependencies remain unchanged.

Version 40.3 adds a collapsible position-scoped review panel with undo/local drafts, bounded JSON templates, explicit per-file plans and optional exact-term numbering. [Validation and package status](docs/current/UPGRADE_COMPLETION_20261119.md) distinguish source checks, native package checks and remaining limitations.

![Version 40.3 review panel with fictional content](assets/showcase/review-v40.3.png)

See the [pre-upgrade review](docs/current/INDEPENDENT_AUDIT_20261226.md) and [validation results](docs/current/REMEDIATION_RESULTS_20261226.md) for test coverage and remaining risks. Always check the final document before sharing.

## Development and contribution

Python, PyQt6, PyMuPDF, RapidOCR, and python-docx. Independent modules own OCR, workers, panels, and document logic; `main.py` coordinates the UI. `version.txt` is the version source.

```powershell
.\venv_win\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv_win\Scripts\python.exe -m ruff check main.py privacyguard tests
powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1
.\venv_win\Scripts\python.exe main.py --self-test
```

The v40.4.7 offline self-test covers on-page and off-page watermark copies, verifies the remaining text, checks signature and seal review and verifies removal of original drawing paths after export. It also covers watermark rereading, exclusion and restoration, preview, undo and export. It continues to check all four scan orientations and the final mask positions. It also checks the pending and confirmed states of a wrapped word, both mask positions and a single replacement. These checks cover specific examples and cannot predict accuracy on other documents. [Test notes in Chinese](docs/current/STATUS.md) · [CI runs](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml)

Contributions to Word XML coverage, PDF sanitization, platform testing, docs, and synthetic fixtures are welcome. Please never attach private documents or passwords to public issues. Read [CONTRIBUTING](CONTRIBUTING.md) and [SECURITY](SECURITY.md).

If PrivacyGuard helps your workflow, a **Star** helps others find it.

## License and attribution

PrivacyGuard is licensed under [GNU GPL v3](LICENSE), version 3 only. The developer and copyright holder is **Wang Li (汪立)**. Anyone may use, modify and redistribute it free of charge, provided that:

- the copyright notice at the top of every source file and the [NOTICE](NOTICE) file are kept;
- modified versions state that they are based on PrivacyGuard, describe the changes, and provide complete source code under GPL-3.0;
- modified versions use a different name and icon and do not present themselves as “脱敏卫士 / PrivacyGuard”, unless permitted in writing.

These attribution, origin and name terms are added under section 7 of the GPL; see [NOTICE](NOTICE), which also lists the third-party components and their licenses. GPL-3.0 does not prohibit commercial use; commercial use and distribution must meet the same conditions.
