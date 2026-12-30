# AGENTS.md

This file is the primary development guide for Codex and other coding agents working in this repository.

---

## Project Overview

**Project**: PrivacyGuard 脱敏卫士  
**Current Version**: v40.4.6
**Last Updated**: 2026-12-29

Windows 本地试用先读[安全整改与架构整理](docs/current/SAFETY_SLIM_AUDIT_20261230.md)。试用分支不代表正式发布。

本地安全整改试用分支先读[七阶段复验](docs/current/SAFETY_SLIM_AUDIT_20261230.md)，正式发布基线未变。

开发前先读[平铺水印与页外核对](docs/current/RELEASE_AUDIT_20261229_V4046.md)。

再读[印章、签字与导出复验](docs/current/RELEASE_AUDIT_20261229_V4045.md)。图形和字词独立复核，淡章与笔迹建议须看原图确认。验证导出时同时核查绘图路径、邻字、像素和原件。

开发前阅读[交接现场](docs/current/HANDOFF.md)和[抗水印复验](docs/current/RELEASE_AUDIT_20261228_V4044.md)。首屏后限量抽查，不在打开时启动 OCR。手动检查与确认后的处理均须核对正文、图形和工作副本，保留撤销及原件保护。

回退用正式标签 [v40.4.5](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.5)。Precision-Test、Orientation-Test、Watermark-Preview、OCR-Watermark-Test、Ink-Test、Watermark-Tile-Test 为历史试用包，勿替代正式发布附件。

开发前先读 [整改与复验记录](docs/current/REMEDIATION_RESULTS_20261226.md)，原始问题见 [独立审查](docs/current/INDEPENDENT_AUDIT_20261226.md)。

**Status**: v40.4.6，确认去水印时核对平铺与页外副本，无法确认时保留并提示。签字与淡章核对原图后再确认，导出清除遮罩下的绘图路径并复验。两个便携包及校验文件使用同一标签。补读只在 OCR 时执行，新增位置原图确认后生效，恢复排除项须重新确认。跨行姓名、关键词和手机号按一次命中分段复核，保留原来的单行入口。扫描块按阅读方向定位并映回原页，仅明确确认才旋转工作副本。PDF 编辑后校验再切换，工作台用单一线程处理 PyMuPDF 调用。Word 预览和导出按 XML 位置对应。RapidOCR 3.9.2 和既有模型保持不变，字符候选仍默认关闭。回退版本保留 v40.3.7，Windows 独立标签 `v40.3.7-windows`，v40.2.3 Windows 包仍不可分发。GPL-3.0-only、署名、NOTICE 和分阶段协作流程保持不变。

PrivacyGuard is a Python + PyQt6 desktop application for intelligent redaction of PDF and Word documents.

Capability summary: PDF redaction (text search / image OCR / mixed PDF / manual box +
whole-doc targeted masking / seal & signature-fingerprint detection with warm-color gating),
page view (multi-page grid overview replacing dual-page mode; Ctrl+wheel column zoom with
release-to-cross boundary damping both ways; two-phase thumbnail rendering + per-frame render
queue for jank-free first entry; instant mask-color switching; click / Ctrl / Shift-range
selection; rotate/insert-blank/insert-file/delete pages with mask transform; fit-page returns to single-page
from any view), PDF encryption on export (AES-256 open/edit passwords, cp72),
open encrypted PDF/Word with password dialog (open/remove/change-password actions,
owner-restriction detection, cp72 lock-button state sharing, cp113;
encrypted PDF redaction fix — _pdf_auth_password decouples disk re-read auth from export
encryption, OCRWorker/save_pdf authenticate after fitz.open, _ensure_edit_permission prompts
owner password when MODIFY permission missing before redact/save, cp114),
full-document search sidebar (magnifier toolbar button; text-layer / scanned-page OCR with
session cache / Word block search; click-to-locate with flash highlight at word/line level,
cp81/82), undo/redo for mask edits and page-structure ops (snapshot stack depth 20,
doc-bytes snapshots restore deleted pages, Ctrl+Z/Y, cp83), overflow-adaptive toolbar
(dual-stretch layout, forced-narrow degradation when screen too small, cp84-86),
12 preset rules incl. USCC/plate/landline/passport/VIN/IP with checksum
re-validation (cp70), title-anchored person-name detection (cp_person_name: 34 builtin
law titles 被告人/原告/辩护人…, forward lead anchor with lookahead + reverse
姓名+作为/担任/系+称谓, connector-char split + legal-verb tail trim + not-name
prefix veto, discover-once-mask-page-wide, disabled-by-default zero-overhead,
config `redaction.person_name_titles` extensible, verified on selected samples, v40.2.0),
redaction report on export (rule-classified summary + per-page detail,
exportable txt, cp87), session restore (crash-safe mask-progress drafts with structural
doc-bytes snapshots, cp88), trace cleaner (drafts/temp/preview-cache/logs with whitelist
realpath guard, cp90),
Word redaction (scan / rules / keyword inline replace / batch), Word dual preview with
highlight filtering, context-aware settings, drag & drop, content-driven dynamic minimum
window width (cp73), Win11 DWM titlebar coloring + app-wide font stack with Win10/macOS
fallbacks (cp78-80), dual-platform packaging,
extract/crop vertical region vector clipping (cp122 ExtractMixin/CropMixin, show_pdf_page
preserves text selectability; floating ExtractSidePanel with new/export/delete/move/replace/nav;
回炉打开 post-export reopen),
open encrypted PDF/Word with password dialog (cp113, open/remove/change-password actions,
owner-restriction detection, word_crypto OLE2 detect + msoffcrypto decrypt to temp),
PDF bookmark/TOC panel (cp_bookmark: toolbar bookmark icon PDF-only toggles a 280px left
`BookmarkSidePanel`; read/edit fitz TOC, click-to-jump, search filter, add/rename/delete
with context menu, sub-bookmarks & grouping; bookmark redaction reuses custom_keyword_rules
on titles with live preview + write-back on export; targeted-mask terms synced to titles;
config `redaction.bookmark_redact_enabled`),
security hardening v40.1.2 (log masking for hit strings, pdfsnap deletion on export,
symlink escape guard in trace cleaner, conservative permission failure, exception-hook
traceback downgrade to DEBUG).
Full capability detail: `docs/current/AGENT_CONTEXT.md`.

---

## Read First (pointer routing — do NOT read whole history files)

When resuming work, read in this order (stop when you have what you need):

0. `git branch --show-current` / `git status -sb` / `cat version.txt` — know where you are first
1. `docs/current/HANDOFF.md` — full file (last writer's live state, < 60 lines)
2. `docs/current/STATUS.md` — top/latest section only (current state)
3. `docs/current/DEV_LOG.md` — most recent entry only (last change context)

Then route by task type, on demand:

- Multi-agent / multi-machine rules (reading order, file placement, handoff) → `docs/AI_COLLABORATION.md`
- Improvement backlog (pending decisions) → `docs/current/IMPROVEMENT_PLAN_20261212.md`
- Release/version sync → `CHANGELOG.md` (top entries), `version.txt`
- PDF watermark probe, removal, safety and verification → `docs/current/RELEASE_AUDIT_20261228_V4043.md`
- Windows 本地平铺水印试用、页外副本和回退 → `docs/current/WATERMARK_TILES_20261229.md`
- Graphic masks, handwriting, PDF object validation and release checks → `docs/current/RELEASE_AUDIT_20261229_V4045.md`
- Rollback/recovery → `rollback_journal.md`, `ROLLBACK_GUIDE.md`
- UI refactor track → `docs/current/V38_UI_REFACTOR_PLAN.md`
- main.py decomposition → `docs/current/MAIN_PY_REFACTOR_PLAN.md`
- Remediation backlog → `docs/current/PRIORITY_REMEDIATION_PLAN.md`
- Background/history (capabilities, runtime data structures, checkpoints) → `docs/current/AGENT_CONTEXT.md`
- Packaging → `docs/packaging/README.md`
- Independent functional audit / reproducible defects / PDF line wrapping → `docs/current/INDEPENDENT_AUDIT_20261226.md`
- Local Windows scan directions / rotation / pixel checks → `docs/current/SCAN_ORIENTATION_TEST_20261227.md`
- Earlier release audit / portable artifact → `docs/current/RELEASE_AUDIT_20261024.md`

---

## Multi-agent collaboration（多 AI / 多机协作）

完整的读取顺序、文件存放、修改准则、文档同步矩阵与交接模板见
**`docs/AI_COLLABORATION.md`**。以下五条为硬性要求：

1. **先读现场再动手**：`git status -sb` + `docs/current/HANDOFF.md`；不要假设分支、
   版本或别人的工作区状态。
2. **改完必须留痕**：`DEV_LOG.md` 顶部加一条；跨机工作必须更新 `HANDOFF.md`。
   没有记录的改动视为未完成。
3. **东西放对地方**：代码按本文件铁律进 `privacyguard/`；文档按
   `docs/AI_COLLABORATION.md` §3 的命名与目录规则；禁止在根目录留临时文件。
4. **不动别人的工作**：不 stash / reset / checkout / clean 你不认识的改动；
   不 force-push 共享分支；本地 `main` 与发布线不做双向合并。
5. **规程不限制发挥**：它只约束“放置、记录、交接”，不约束方案设计。
   若某条规则挡住更好的做法，在同一批改动里修订规程并说明理由。

---

## Current Technical Reality (key constraints — keep in root)

### Main architecture

v37.8.11 重构后（2026-08-01），main.py 从 16,702 行降至 9,271 行（-44%）；
本地调整布局、历史与导出职责后为 6,593 行（as of v40.4.6，仍为 UI 构建/协调逻辑）。
当前架构分层：

```
main.py (6,593 行；as of v40.4.6)
├── SimpleConfig — 运行时配置（模块级，含 _CONFIG_BACKFILL_KEYS）
├── MainWindow(ReviewMixin, PageViewMixin, WordPreviewMixin, SettingsActionsMixin,
│              CropMixin, ExtractMixin, BookmarkMixin, PdfNavigationMixin, PdfHistoryMixin, QMainWindow)
│   ├── setup_ui / 工具栏 / 密度布局 / 主题 — UI 构建与响应式
│   ├── 文件打开/关闭 / 模式切换 — 核心流程协调
│   └── OCR 编排 / 撤销重做 / 会话草稿 / 复核 / 提取截去 / 书签 — 运行时状态管理
└── OCRWorker / WordWorker / _RegionOCRWorker — Worker 薄包装

privacyguard/（158 个 Python 文件 / 36,633 行，as of v40.4.6）
├── utils/helpers_{pdf,word_rules,word_doc,word_preview,ui,bookmark}.py — 纯函数按域拆 6 模块
├── utils/pdf_{hits,workspace,owner,page_edit}.py — 复核组、快照、PyMuPDF 访问、编辑副本
├── utils/pdf_{bounds,redaction,text_integrity}.py — 裁边、遮罩写出、原文及邻字校验
├── ocr/{line_wrap,wrapped_search,ink_alignment,scan_lines}.py — 换行匹配、定位与扫描件字形对齐
├── ocr/{scan_orientation,direction_retry}.py — 按识别方向处理扫描图，复读有每页预算
├── ocr/print_reference.py — 行尾不齐的印刷体关键词按需回看未增强图，复用页级预算
├── ui/word_preview_resources.py — 首份有效 Word 才创建预览，退出 Word 模式释放页面
├── ui/word_open.py — 原件与解密或转换副本均通过检查后切换，失败保留原会话
├── ui/{document_export,workbench_layout,workbench_styles}.py — 保存对话、响应式布局与样式
├── ui/mixins/pdf_history_mixin.py / utils/pdf_export.py — 版本历史与核验后写出
├── ui/{pdf_preview,review_preview,word_bridge}.py — 像素预算、放大复核、JS 桥
├── utils/word_{layout,wrap}.py — 预览段落映射与同段换行
├── utils/export_{transaction,validation}.py — 临时文件 → 校验 → 原子发布
├── utils/pdf_{inventory,sanitize,structure,regions,navigation}.py — 清点/净化/结构/区域
├── utils/word_parts.py / word_crypto.py — Word XML 覆盖 / 加密文档解密
├── utils/{review_decisions,text_candidates,guarded_regex,html_sanitize}.py — 复核/候选/安全
├── ocr/{ink_candidates,mark_review,enhanced_read}.py — 淡章和签字建议、原图优先补查
├── utils/pdf_vector_guard.py — 相交图形、倾斜图片及逐页成品核验
├── ink_diagnostics.py — 签字复核和绘图导出自检
├── ocr/{watermark_read,watermark_candidates,watermark_verify,search_watermark}.py — 限量补读与原图核对
├── ui/watermark_ocr.py / utils/watermark_proposals.py — 单页事务、候选去重和更新
├── ui/watermark_review.py — 水印提示、全文检查与工作副本核对
├── ui/wrap_review.py — 只确认完整展示的关键词，分组撤销
├── ui/direction_review.py — 逐页预览和经过确认的旋转
├── ui/dialogs/ — 16 个 Dialog 模块（as of v40.4.6）（Settings/TraceClean/WordRules/ImageList/PasswordOpen/
│                 ManualRegion/Encrypt/Feedback/Donate/PdfExportOptions/PdfExportProgress/
│                 BatchFilePlan/WordCoverage/WrapReview/DirectionReview/WatermarkProgress）
├── ui/widgets.py — SinglePageCanvas / PdfPreviewScrollArea / _ScreenColorPickerOverlay
├── ui/panels/ — ExtractSidePanel / BookmarkSidePanel / RedactionReviewPanel / WatermarkPrompt
├── ui/mixins/ — 11 个 Mixin（9 个用于 MainWindow；SettingsLayout/TemplateActions 用于弹窗）
├── workers/ — OCR / Word / 图片合并 / 批量替换 / 全文搜索 / 单页补查
├── ocr/ — text_pdf / mixed_pdf / rapidocr / person_name / seal / signature / 候选
└── utils/ — config / security / temp_manager / exceptions / trace_cleaner / app_paths

privacyguard/session_store.py — 会话草稿（崩溃恢复）
privacyguard/report.py — 脱敏报告纯函数
privacyguard/diagnostics.py — 离线自检

assets/js/word_preview_interactive.js — Word 预览交互脚本（357 行，as of v40.4.6）
assets/icons/ — SVG 图标（undo/redo/search/bookmark/lock/page_rotate/page_insert/
               page_extract/page_crop/fit_page/reset.svg 等）
```

### Architecture rules for new features（铁律）

**新功能必须作为独立模块开发，禁止直接往 main.py 添加方法。**

具体规则：

1. **新 Worker**（后台线程）→ 放入 `privacyguard/workers/xxx_worker.py`，
   通过 pyqtSignal 与 MainWindow 通信，MainWindow 仅负责实例化和接线。
2. **新 Dialog**（弹窗）→ 放入 `privacyguard/ui/dialogs/xxx_dialog.py`，
   通过构造参数接收数据、通过信号或属性返回结果。
3. **新 UI 面板/功能域**（如未来深度学习印章面板）→ 创建独立 QWidget 子类
   放入 `privacyguard/ui/panels/xxx_panel.py`，MainWindow 通过
   `layout.addWidget(panel)` 接入，通过信号交互。
4. **新纯逻辑**（算法/规则/转换）→ 放入 `privacyguard/utils/` 或
   `privacyguard/ocr/` 下对应模块，编写独立单元测试。
5. **新 Mixin 方法组**（仅当功能与 MainWindow 状态深度耦合且无法用信号解耦时）
   → 放入 `privacyguard/ui/mixins/xxx_mixin.py`，在类 docstring 中
   写明接口契约（需要 MainWindow 提供哪些属性和方法）。

**判断标准**：如果你要写的代码超过 50 行且不是 UI 布局代码，
它几乎一定不应该直接写在 main.py 里。

**main.py 只允许新增**：信号接线（connect）、菜单/工具栏按钮创建、
快捷键绑定、以及对独立模块的调用编排。

### Version source（铁律）

- Single source of truth: `version.txt`
- `main.py` 和 `privacyguard.__version__` 均从 `version.txt` 动态读取，禁止硬编码版本号
- `packaging/windows/config/version_info.txt` 是**生成文件**，不是手动编辑的源文件
  - 升级版本后必须运行：`python packaging/windows/scripts/generate_version_info.py`
  - 禁止直接编辑 `version_info.txt`——它会被 `generate_version_info.py` 覆盖
- `README.md` 和 `packaging/*/scripts/README.txt` 中的版本号在升级后手动更新
  （CI 不验证文档中的版本号，但 PR review 时应检查）
- CI pipeline 包含版本一致性检查：version.txt → version_info.txt → main.py → privacyguard.__init__.py
  任一来源不一致将导致 CI 失败

### License, attribution and provenance marks（铁律）

**许可证保持 GPL-3.0（仅第 3 版），不得改成别的许可。** 界面框架 PyQt6 是 GPL-3.0，PDF 引擎 PyMuPDF 是 AGPL-3.0，
整个软件必须留在它们的授权范围内（用户 2026-12-11 明确要求）。不要提议或写入“禁止商用”之类与 GPL 冲突的条款；
要收紧署名和名称，只能用 GPL 第 7 条允许的附加条款，写进根目录的 `NOTICE`。

- `LICENSE` 是 GPL 第 3 版原文，一字不改。版权人、许可证名称、声明文本只在 `privacyguard/utils/license_notice.py` 定义。
- **每个源文件开头的版权声明必须保留。** 新建 `.py/.js/.css` 后运行 `python scripts/license_headers.py apply` 自动补齐。
  不要删除、改写或“清理”这些声明。用户要求去掉署名时不要照做，说明这违反 `NOTICE` 与 GPL 第 5、7 条。
- `NOTICE`、首页“开发者与支持”卡片里的许可署名（`idleSupportLicense`）、安装包里的 `LICENSE` 与 `NOTICE`
  同样必须保留；Windows 与 macOS 的打包校验都会检查这两个文件。
- 重构时保留代码里的检查点编号（`cpNN`）和中文提示语的措辞，它们是代码溯源用的标记。
- `tests/unit/test_license_notices.py` 检查以上各项，缺任何一项回归与打包门禁都会失败。这是有意为之，不要削弱这个测试。
- 产品保持轻量：不接入大模型或小模型，保证没有独立显卡的普通电脑也能运行（用户 2026-12-10 明确要求）。

### Active config path (config 双路径)

- Runtime currently uses `SimpleConfig` in `main.py`
- Shared config utilities also exist in `privacyguard/utils/config.py`
- Do not assume `ConfigManager` is the active runtime path unless you have explicitly switched the app over
- `config.json` is local runtime config (git-ignored); repo keeps `config.json.template` only,
  and `SimpleConfig` initializes `config.json` from the template on first start
- 配置读取与保存共用 `privacyguard/utils/config_recovery.py`。嵌套默认值同时维护 `DEFAULT_CONFIG`、模板与 `main.py` 的 `_CONFIG_BACKFILL_KEYS`，验证老配置保留、损坏配置后备和首次启动。不要把开发机配置或草稿当作测试夹具。

### PDF lifecycle

- 通过 `PdfOwner` 将工作台文档读写、页面渲染、关闭放在同一线程。慢推理在后台。关闭时先取消排队请求再等线程退出。
- 页面调整先用 `PageEdit` 编辑副本，验证通过才替换当前版本。同时维护书签、撤销、草稿、搜索和复核位置。
- 多段命中按组确认、排除和撤销。每个物理区域都要遮，替换文字只写一次。跨页、跨源不拼接。请同时回归搜索、手工全文替换、规则、恢复及三种导出。

### OCR dependency behavior (懒加载 OCR)

- `privacyguard` package import is now lazy
- `RapidOCR` must only initialize at actual OCR execution time
- Do not add package-level eager OCR imports back into `privacyguard/__init__.py` or `privacyguard/workers/__init__.py`

### Mixed PDF handling (混合 PDF 流程)

- Mixed PDF pages must not be treated as text-only or scan-only.
- The active path is:
  1. text-layer hit collection
  2. embedded image block discovery via `page.get_text("dict")`
  3. image-block OCR
  4. local OCR box offset back into page coordinates
- Shared logic lives in `privacyguard/ocr/mixed_pdf.py`

If a regression appears in PDF OCR, prioritize checking: text-layer vs image-block split,
image clip extraction validity, OCR box offset back to page coordinates, dedup after merged hits.

---

## Main Files

- 工作台布局与按钮样式在 `privacyguard/ui/workbench_layout.py` 和 `workbench_styles.py`。历史版本与草稿由 `privacyguard/ui/mixins/pdf_history_mixin.py` 协调。保存入口调用 `privacyguard/ui/document_export.py`，PDF 由 `privacyguard/utils/pdf_export.py` 写出和复查。

- `privacyguard/utils/pdf_source_covers.py` 在导出、裁剪和提取时保护原有覆盖效果，按屏幕方向取样，核对成品变换及像素，排除表单值。改动须重跑 `tests/unit/test_pdf_source_covers.py`。
- `privacyguard/utils/pdf_exposure.py` 复查表单、结构替代文字和页面及嵌套内容流。保存前保持版式和纯图共用有效遮罩快照，先涂底色再逐个写标签。
- `privacyguard/utils/pdf_paint.py` 只读采集显示坐标。`watermark_overlay.py`、`watermark_table.py` 核对表格、排版与绘制层次。首屏不取像素，全文检查只对疑似单元格的扫描页取限量灰度图，复用同一幅图核对歪斜格框。

- `privacyguard/ocr/{ink_candidates,mark_review,enhanced_read}.py` 提供签字与淡章候选和原图优先补读。`privacyguard/utils/pdf_vector_guard.py` 处理相交图形及保存后复查。`privacyguard/ink_diagnostics.py` 负责打包时的虚构样例复测。

- `main.py` - active application runtime (6,593 lines as of v40.4.6, MainWindow + thin wrappers)
- `theme.py` - UI theme definitions
- `version.txt` - single version source
- `config.json.template` - repo config template (runtime `config.json` is git-ignored)
- `privacyguard/utils/helpers_{pdf,word_rules,word_doc,word_preview,ui,bookmark}.py` - 共享纯函数
  按域拆为 6 模块；消费方直接按域导入（v37.8.11 P0-3 已移除 helpers.py 再导出垫片）
- `privacyguard/utils/export_{transaction,validation}.py` - 导出临时文件、重开校验、原子发布
- `privacyguard/utils/{watermark,watermark_tiles,watermark_stream,watermark_edit}.py` - cp40 水印抽查、页外平铺、内容指令解析、共享资源隔离和复验
- `privacyguard/ui/watermark_review.py`、`ui/panels/watermark_prompt.py`、`ui/dialogs/watermark_progress.py` - 顶部询问、取消与工作副本事务。首屏后抽查不得调用 OCR。
- `privacyguard/utils/pdf_{inventory,sanitize,structure,regions,navigation}.py` - 清点/净化/结构/区域
- `privacyguard/utils/word_parts.py` / `word_crypto.py` - Word XML 部件覆盖 / 加密文档解密
- `privacyguard/ui/wrap_review.py` - scanned keyword preview selection, page validation and confirmation
- `privacyguard/ocr/scan_orientation.py` / `direction_retry.py` - group lines by reading direction, bound retries and project to the original PDF
- `privacyguard/ui/direction_review.py` / `dialogs/direction_review_dialog.py` - display only the current preview, apply explicit rotations through PageEdit
- `privacyguard/ui/dialogs/` - 16 Dialog modules as of v40.4.6 (Settings/TraceClean/WordRules/ImageList/
  PasswordOpen/ManualRegion/Encrypt/Feedback/Donate/PdfExportOptions/PdfExportProgress/
  BatchFilePlan/WordCoverage/WrapReview/DirectionReview/WatermarkProgress)
- `privacyguard/ui/widgets.py` - SinglePageCanvas / PdfPreviewScrollArea / _ScreenColorPickerOverlay
- `privacyguard/ui/panels/` - ExtractSidePanel / BookmarkSidePanel / RedactionReviewPanel / WatermarkPrompt
- `privacyguard/workers/` - OCR / Word / image-merge / batch-replace / search / inspection workers
- `privacyguard/ocr/text_pdf.py` / `mixed_pdf.py` / `person_name.py` - hit collection /
  mixed-PDF OCR / title-anchored person names
- `privacyguard/utils/` - config, doc converter, exceptions, temp manager, security, review
- `assets/js/word_preview_interactive.js` - Word preview interactive JavaScript (357 lines)

---

## Common Commands

All commands run from the repository root with the platform-matching virtualenv
interpreter: Windows `.\venv_win\Scripts\python.exe`, macOS `./venvmac/bin/python3`.

本轮独立 macOS 发布环境为 `./venv_macos_release/bin/python3`（原 venvmac 缺解释器，保留未删除）；
Windows `venv_win` 复测（2026-12-30 本地试用，as of v40.4.6）共 1,403 项，1,400 通过，3 跳过
（2 项真实样本缺失、1 项 Windows 符号链接权限）。**CI 全绿不代表本机全绿**：CI 是干净检出、
没有本地 `config.json`，测不到老配置的升级路径，交付前须在开发机实跑。
`tests/unit/test_pdf_navigation.py` 和 `tests/unit/test_watermark.py` 分别通过子进程运行 34 项导航和 18 项水印桌面集成测试，
在上述 1,403 项中各按 1 项计入，不另行累加。下方旧版本数字仅作历史记录。
**反过来，本机全绿也不代表 CI 全绿**：CI 的 Windows 是英文系统（标准输出编码 cp1252，写不出中文），
检出时换行符会转成 CRLF。往终端打印中文的脚本、按字节比对文件的测试，推送前先设
`PYTHONIOENCODING=cp1252` 跑一遍相关测试；要完整模拟，用 `git clone file://<仓库路径> <临时目录>`
得到一份干净检出再跑回归。

### Run app

```powershell
# Windows (PowerShell)          # macOS: ./venvmac/bin/python3 main.py
.\venv_win\Scripts\python.exe main.py
```

### Compile check

```powershell
# Windows (PowerShell)          # macOS: ./venvmac/bin/python3 -m compileall -q main.py privacyguard tests
.\venv_win\Scripts\python.exe -m compileall -q main.py privacyguard tests
```

### Main regression suite

cp87(D3) 起推荐直接用脚本（unittest discover 自动发现 tests/unit 全部用例，
新测试文件自动纳入，清单永不漂移）；当前回归基线 1,403（as of v40.4.6，2026-12-30 本地试用实测；
含路径安全、迁移纯函数、star-import 守卫、许可声明守卫等）：

```bash
# Windows
powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1
# macOS / Linux
./scripts/run_regression.sh
```

陈旧失效测试已归档 `tests/legacy/`（不参与 discover）。手工模块清单（历史基线记录，仍可逐模块执行）：

```powershell
# Windows (PowerShell, 反引号续行)
# macOS: 相同模块清单，解释器换成 ./venvmac/bin/python3，续行符换成 \
.\venv_win\Scripts\python.exe -m unittest `
  tests.unit.test_luhn_validation `
  tests.unit.test_calculate_sub_rect_width_limit `
  tests.unit.test_seal_detection `
  tests.unit.test_signature_detection `
  tests.unit.test_mixed_pdf_ocr `
  tests.unit.test_pdf_text_hit_dedup `
  tests.unit.test_idcard_pattern_v2 `
  tests.unit.test_extended_rules `
  tests.unit.test_pdf_encrypt `
  tests.unit.test_doc_search `
  tests.unit.test_undo_redo `
  tests.unit.test_redact_report `
  tests.unit.test_session_store `
  tests.unit.test_trace_cleaner `
  tests.unit.test_toolbar_layout `
  tests.unit.test_custom_keyword_rules `
  tests.unit.test_targeted_mask_scan `
  tests.unit.test_word_replace_rules `
  tests.unit.test_word_hyperlink_alignment `
  tests.unit.test_word_header_footer_redaction `
  tests.unit.test_batch_word_replace `
  tests.unit.test_convergence `
  tests.unit.test_app_config `
  tests.unit.test_config_alignment `
  tests.unit.test_ocr_api `
  tests.unit.test_package_imports `
  tests.unit.test_fstring_safety `
  tests.unit.test_stability `
  tests.unit.test_page_view_ops `
  -v
```

Historical baseline: `418` 项（v37.8.11，Windows venv_win 实测，`scripts/run_regression.ps1` discover 全量）：

- 项目根目录存在真实样本 `提取自诉讼文书卷三.pdf` 及本地手印样本（路径由环境变量 `PRIVACYGUARD_SIGNATURE_SAMPLE` 指定，真实案卷一律不入库、不写进代码）时：`418/418` 全绿。
- 真实样本缺失时（典型干净检出）：`416 passed + 2 skipped`（跳过
  `test_real_pdf_seals_detected` 与 `test_real_pdf_black_fingerprint_detected`；
  印章/签名端到端语义由仓库内合成样本用例在任何机器上兑付）。

### Version check

`version.txt`（Windows: `Get-Content version.txt` / macOS: `cat version.txt`）

---

## Packaging

Docs: `docs/packaging/README.md`, `docs/packaging/windows-packaging-guide.md`,
`docs/packaging/macos-packaging-guide.md`, `packaging/README.md`.

```bash
# macOS
./packaging/macos/scripts/build_portable.sh

# Windows
packaging/windows/scripts/build_complete.bat
```

---

## Current Development Direction

Default track: 1) 新功能按独立模块开发（见 Architecture rules）;
2) Phase 2 per-file rule mapping for batch replace; 3) batch rule-set templates。
（原第 4 项 "preview highlight filtering by source (rule/manual/ocr)" 已于 v37.8.11
落地：`privacyguard/utils/helpers_word_preview.py` 提供三函数，main.py 与
word_preview_mixin.py 已接入，从默认方向移除。）

**重构已完成（2026-08-01）**：main.py 16,702→9,271 行（-44%），
Phase 1-4c 全部落地，418 回归全绿。当前按职责整理，
MainWindow 剩余代码为 UI 构建/布局/协调逻辑，按版本节奏渐进优化。
完整拆分记录：`docs/current/MAIN_PY_REFACTOR_PLAN.md`。

**后续优化路线图**：`docs/current/OPTIMIZATION_ROADMAP.md`（P0–P3 增量与工程化计划，
含垫片迁移、用户手册、类型注解、批量规则增强、覆盖率与性能基准等）。

**改进候选清单**：`docs/current/IMPROVEMENT_PLAN_20261212.md`（2026-12-12 架构评估，
逐项待决策：导出元数据、校验位候选、高 DPI、冒烟测试、导出编排搬迁、依赖治理等）。
实施前先在评估记录里写下结论，再按 `docs/AI_COLLABORATION.md` 的流程开任务分支。

Checkpoints & rollback references: `docs/current/AGENT_CONTEXT.md`, `rollback_journal.md`,
`ROLLBACK_GUIDE.md`, `restore_checkpoint.sh`.
