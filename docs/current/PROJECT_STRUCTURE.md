# PrivacyGuard 当前项目结构说明

> 仅保留当前生效结构与路径，不再混用旧版目录命名和历史脚本名。
> 目录增删必须同步本文件与 `ARCHITECTURE.md` §3（规则见 `docs/AI_COLLABORATION.md` §3）。

最后更新 2026-12-31 ｜ 正式基线 v40.4.7 ｜ [双平台复验](RELEASE_AUDIT_20261230_V4047.md)

---

## 根目录关键文件

```text
PrivacyGuard/
├── main.py                  # 活动运行时（MainWindow 协调器）
├── theme.py                 # 浅色主题常量与字体栈
├── version.txt              # 版本唯一来源
├── config.json.template     # 配置模板（运行时 config.json 为本地文件，git-ignored）
├── requirements.txt         # 运行时依赖（精确 pin）
├── requirements-dev.txt     # 打包/质量工具
├── ruff.toml                # lint 配置（E9 + F）
├── README.md / README_EN.md
├── .github/                 # CI、PR 模板、Copilot 指引和问题模板
├── scripts/                 # 开发及复验工具，含 check_architecture.py 与 architecture_limits.json
├── AGENTS.md                # 开发指南（单一事实来源）
├── CLAUDE.md                # 指向 AGENTS.md 的指针
├── CONTRIBUTING.md
├── ARCHITECTURE.md
├── CHANGELOG.md
├── SECURITY.md / NOTICE / LICENSE
├── ROLLBACK_GUIDE.md / rollback_journal.md / restore_checkpoint.sh
├── WINDOWS_BUILD_README.md / BUILD_WINDOWS_PORTABLE.bat
└── HOME_REDESIGN_PREVIEW.html   # 设计预览稿，运行时未加载
```

---

## 代码目录

```text
privacyguard/                    # 运行时模块，详细计数按复验提交核对
├── ink_diagnostics.py           # 签字和印章的桌面自检
├── __init__.py                  # 懒加载导出
├── report.py                    # 脱敏报告纯函数
├── session_store.py             # 会话草稿与结构快照
├── trace_cleaner.py             # 痕迹清理（白名单守卫）
├── diagnostics.py               # 离线自检
├── ocr/
│   ├── ink_candidates.py / mark_review.py  # 图形待核对位置
│   ├── enhanced_read.py         # 原图优先及浅色行补读
│   ├── base.py / manager.py     # 引擎抽象与管理
│   ├── rapidocr.py              # RapidOCR 引擎（懒加载）
│   ├── model_paths.py           # 本地模型路径
│   ├── text_pdf.py              # 文本型 PDF 命中 + 校验位
│   ├── line_wrap.py / wrapped_search.py / ink_alignment.py / scan_lines.py
│   ├── scan_orientation.py / direction_retry.py  # 扫描方向、坐标回映和有条件复读
│   ├── watermark_read.py / watermark_verify.py / watermark_candidates.py / search_watermark.py
│   ├── print_reference.py                       # 整词跨行时核对未增强的图像
│   ├── glyph_bounds.py / scan_detail.py          # 按原始扫描网格核对笔画
│   ├── mixed_pdf.py             # 混合 PDF
│   ├── person_name.py           # 称谓锚定人名（纯规则）
│   ├── seal_detection.py        # 印章
│   ├── signature_detection.py   # 签名手印
│   ├── financial_candidates.py  # 账票候选
│   ├── local_inspection.py      # 单页补查
│   ├── char_alignment.py / pdf_keyword_hits.py / search_content.py
│   └── __init__.py
├── ui/
│   ├── word_open.py             # 导入、解密、旧格式转换与工作副本管理
│   ├── panels/home_page.py / dialogs/home_qr.py  # 试用首页、公众号与赞赏码
│   ├── workbench_layout.py / workbench_styles.py / document_export.py
│   ├── sky_icons.py / panels/workspace_header.py / panels/document_bar.py
│   ├── panels/page_rail.py / panels/region_context.py / panels/review_list.py
│   ├── word_workspace.py / word_presentation.py
│   ├── dialogs/dialog_chrome.py / dialogs/form_chrome.py
│   ├── widgets.py               # SinglePageCanvas / PdfPreviewScrollArea / 取色
│   ├── pdf_preview.py / review_preview.py / word_bridge.py
│   ├── office_style.py / toolbar_actions.py   # 共享样式、工具栏测量和收纳
│   ├── extract_preview.py       # 提取预览、片段标记与结果页
│   ├── panels/document_bar.py / panels/crop_preview.py  # 底栏、截去预览
│   ├── word_preview_resources.py # 按需加载与释放 Word 私有预览，核对加载状态
│   ├── wrap_review.py           # 跨行候选的筛选、预览与成组确认
│   ├── watermark_ocr.py         # 单页补查和任务保护
│   ├── watermark_review.py      # 打开后抽查，人工确认后检查全文和编辑工作副本
│   ├── direction_review.py      # 方向预览和页面旋转事务
│   ├── dialogs/                 # 设置、导出、复核等窗口
│   │   ├── watermark_progress.py # 可取消的检查和复验进度
│   │   ├── direction_review_dialog.py # 逐页看方向、选择是否转正
│   │   └── wrap_review_dialog.py # 预览两个行段后确认，或转到逐条复核
│   ├── panels/                  # Extract / Bookmark / RedactionReview / WatermarkPrompt
│   │   └── watermark_prompt.py  # 文档标题旁的水印提示
│   └── mixins/                  # 11 个 Mixin（9 个用于 MainWindow）
│       └── pdf_history_mixin.py  # 工作版本和会话草稿
├── utils/
│   ├── helpers_pdf.py           # PDF 命中/几何/加密
│   ├── helpers_word_rules.py    # Word 规则
│   ├── helpers_word_doc.py      # docx 读写
│   ├── helpers_word_preview.py  # Word 预览
│   ├── helpers_ui.py            # 无 Qt 的 UI 计算
│   ├── helpers_bookmark.py      # 书签转换
│   ├── word_parts.py / word_crypto.py / word_layout.py / word_wrap.py
│   ├── pdf_owner.py / pdf_workspace.py / pdf_page_edit.py / pdf_hits.py
│   ├── pdf_vector_guard.py      # 矢量、多段涂黑、继承资源和单页重建
│   ├── pdf_source_covers.py     # 保护可见覆盖、定位链接和重建局部页面
│   ├── pdf_export.py           # 导出快照、工作副本和复验
│   ├── pdf_exposure.py          # 表单与独立替代文字保护
│   ├── pdf_bounds.py / pdf_redaction.py / pdf_text_integrity.py
│   ├── image_import.py / config_recovery.py / scan_state.py / text_ranges.py
│   ├── pdf_inventory.py / pdf_sanitize.py / pdf_structure.py / pdf_regions.py / pdf_navigation.py
│   ├── export_transaction.py / export_validation.py
│   ├── review_decisions.py / text_candidates.py / literal_keywords.py / rule_templates.py
│   ├── guarded_regex.py / regex_service.py / html_sanitize.py
│   ├── config.py / app_paths.py / security.py / temp_manager.py
│   ├── logger.py / exceptions.py / worker_lifecycle.py
│   ├── doc_converter.py / document_import.py / document_source.py
│   ├── watermark_proposals.py   # 补读位置去重与替换内容更新
│   ├── watermark.py / watermark_tiles.py / watermark_stream.py / watermark_edit.py
│   ├── pdf_paint.py / watermark_overlay.py / watermark_table.py
│   ├── toolbar_geometry.py / license_notice.py
│   └── __init__.py
└── workers/
    ├── ocr_worker.py            # OCR + 印章 + 签名编排
    ├── word_worker.py
    ├── batch_replace_worker.py
    ├── search_worker.py
    ├── inspection_worker.py
    ├── image_merge.py
    └── __init__.py
```

```text
assets/
├── icons/                       # SVG 图标
├── js/word_preview_interactive.js
├── logo/                        # 图标生成脚本与素材
├── showcase/                    # README 截图
└── wx_qrcode.png
```

---

## 文档目录

```text
docs/
├── AI_COLLABORATION.md          # 多 AI / 多机协作规程
├── current/
│   ├── STATUS.md                # 当前状态（新在上）
│   ├── DEV_LOG.md               # 变更日志（新在上）
│   ├── HANDOFF.md               # 交接现场
│   ├── AGENT_CONTEXT.md         # 背景与运行时细节
│   ├── IMPROVEMENT_PLAN_20261212.md
│   ├── PROJECT_STRUCTURE.md     # 本文件
│   ├── RELEASE_CHECKLIST.md
│   ├── OPTIMIZATION_ROADMAP.md
│   ├── PRIORITY_REMEDIATION_PLAN.md
│   ├── MAIN_PY_REFACTOR_PLAN.md
│   ├── V38_UI_REFACTOR_PLAN.md
│   ├── RELEASE_AUDIT_20261024.md
│   ├── REPOSITORY_AUDIT_20261102.md
│   ├── REDACTION_UPGRADE_PLAN_20261118.md
│   ├── UPGRADE_COMPLETION_20261119.md
│   └── *_EVIDENCE_*.json / audit_inventory_*.json
├── guides/                      # USER_GUIDE / TESTING_GUIDE / CLAUDE_CODE_TIPS
├── packaging/                   # 双平台打包指南
├── diary/                       # 过程日记（非必需）
├── features/                    # UI 概念稿
├── marketing/                   # 对外展示材料
└── archive/                     # 历史归档，只进不出
```

```text
user-guides/
├── 用户使用手册.md
└── v40.3安全升级快速说明.md
```

---

## 打包目录

```text
packaging/
├── README.md
├── OCR_PACKAGING.md
├── macos/
│   ├── assets/PrivacyGuard.icns
│   ├── config/PrivacyGuard.spec + entitlements.plist
│   ├── docs/MACOS_BUILD_GUIDE.md
│   └── scripts/                 # build_portable / build_complete / sign / notarize / check
└── windows/
    ├── assets/icon.ico
    ├── config/                  # spec / .iss / hooks / version_info.txt（生成）
    ├── docs/WINDOWS_BUILD_GUIDE.md
    └── scripts/                 # 四步 bat / build_portable.py / 依赖校验 / 诊断
```

说明：

- 打包说明以 `docs/packaging/*.md` 为主；`packaging/*/docs/*.md` 为目录内索引。
- `version_info.txt` 由 `packaging/windows/scripts/generate_version_info.py` 生成，禁止手改。

---

## 构建与发布目录（本地生成，不入库）

```text
backups/iteration_checkpoints/   # 本地检查点
build/  dist/                    # PyInstaller 产物
releases/macos/                  # 便携包与校验（二进制被 .gitignore 排除）
releases/windows/
releases/candidates/<topic>/    # 独立试用，禁止替代正式包
```

---

## 当前版本信息（as of v40.4.7）

- **版本**：v40.4.7（`version.txt` 为唯一来源）
- **运行时**：Python 3.11（Windows `venv_win` / macOS `venv_macos_release`）
- **模块与测试** 参见[当前复验](RELEASE_AUDIT_20261230_V4047.md)。`tests/integration/desktop_release_check.py` 在 Windows 和 macOS 原生 Qt 后端核对多档缩放与画布坐标。用例由 `tests/unit` 自动发现，`tests/legacy` 不参与。
- **存放与清理** 统一查阅[协作规程 §3](../AI_COLLABORATION.md)。交接、日志与状态各自保留一个入口。
