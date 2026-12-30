# 架构说明 | PrivacyGuard 脱敏卫士

> 本文档描述 PrivacyGuard 的分层架构、模块职责、关键设计决策与扩展规则。
> 编码前必读 [AGENTS.md](AGENTS.md)（开发指南，单一事实来源）、
> [CONTRIBUTING.md](CONTRIBUTING.md)（贡献流程）与
> [docs/AI_COLLABORATION.md](docs/AI_COLLABORATION.md)（多 AI / 多机协作规程）。

正式基线为 [v40.4.7](docs/current/RELEASE_AUDIT_20261230_V4047.md)。前期改动详见[七阶段整理](docs/current/SAFETY_SLIM_AUDIT_20261230.md)及[复查](docs/current/RECHECK_AUDIT_20261230.md)。文件数量与复测结果以对应提交的记录为准。

## 1. 总体架构

PrivacyGuard 是单进程桌面应用，采用**协调器 + 共享模块包**的分层架构。

```
┌─────────────────────────────────────────────────────────────┐
│  main.py — MainWindow 协调器（v40.4.7）                │
│  ┌─────────────┬──────────────┬───────────────────────────┐ │
│  │ UI 构建/布局  │ 文件/模式协调  │ OCR 编排/撤销重做/会话草稿  │ │
│  └─────────────┴──────────────┴───────────────────────────┘ │
│         │ Mixin 接入            │ 实例化 + 信号接线           │
│         ▼                      ▼                            │
│  ┌──────────────────────┐   ┌──────────────┐                │
│  │ 9 个 MainWindow Mixin │   │ WebViewBridge│ JS-Python 桥接  │
│  └──────────────────────┘   └──────────────┘                │
└─────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  privacyguard/ — 共享模块包（按业务职责独立实现）             │
│  ┌────────┬────────┬──────────┬──────────┬───────────────┐  │
│  │ utils  │   ui   │ workers  │   ocr    │ report/session │  │
│  │ 纯函数  │widgets │ QThread  │ 引擎+算法 │ trace_cleaner  │  │
│  │ config │dialog  │ 信号通信  │ 懒加载    │ diagnostics    │  │
│  │security│panels  │          │          │               │  │
│  └────────┴────────┴──────────┴──────────┴───────────────┘  │
└─────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  外部依赖：PyQt6 ｜ PyMuPDF ｜ RapidOCR ｜ OpenCV ｜ python-docx │
└─────────────────────────────────────────────────────────────┘
```

### 设计原则

1. **协调器不写算法**：`main.py` 只负责 UI 构建、布局、菜单/工具栏、快捷键、
   信号接线和模块调用编排。
2. **新功能独立模块**：超过 50 行的非 UI 布局代码不应写在 `main.py`（见 §6）。
3. **单一真实来源**：同类逻辑只保留一份活动实现，禁止 `main.py` 与
   `privacyguard/*` 平行副本。
4. **懒加载重依赖**：OCR 等重依赖延迟到真正使用时才初始化。

---

## 2. 分层职责

### 2.1 表现层 — `main.py`

`main.py` 顶层有五个类（v40.4.6）：

| 类 | 职责 |
|---|---|
| `SimpleConfig` | 运行时配置（模块级单例 `config`），含老配置回填 `_CONFIG_BACKFILL_KEYS` |
| `OCRWorker(_ModularOCRWorker)` | 薄兼容包装，算法在 `privacyguard/ocr/` |
| `_RegionOCRWorker(QThread)` | 局部区域 OCR（框选后识别） |
| `WordWorker(_ModularWordWorker)` | 薄兼容包装，算法在 `workers/word_worker.py` |
| `MainWindow(...)` | 主窗口协调器，继承 9 个 Mixin + `QMainWindow` |

`MainWindow` 的职责域：

| 职责域 | 说明 |
|---|---|
| UI 构建 | 工具栏、密度布局、主题、响应式适配、首页信号接线 |
| 流程协调 | 文件打开/关闭、PDF/Word 模式切换 |
| Worker 编排 | 实例化 OCR/Word/Search 等 Worker，接线信号槽 |
| 状态管理 | 撤销重做栈、会话草稿、配置读写、复核状态 |
| JS 桥接 | 通过 `ui/word_bridge.py` 接入 `WebViewBridge` 和 Word 预览事件 |

**铁律**：`main.py` 只允许新增信号接线、菜单/工具栏按钮、快捷键绑定、
对独立模块的调用编排。

### 2.2 Mixin 层 — `privacyguard/ui/mixins/`

Mixin 仅用于“与宿主窗口状态深度耦合、无法用信号解耦”的场景。
每个 Mixin 必须在类 docstring 写明接口契约（需要宿主提供哪些属性和方法）。
**注意：契约只是文字，没有静态检查**，新增 Mixin 前先考虑独立 Panel/Worker。

| Mixin | 行数 | 宿主 | 职责 |
|---|---|---|---|
| `PdfHistoryMixin` | 455 | MainWindow | 历史版本、撤销重做、重置与草稿 |
| `PageViewMixin` | 762 | MainWindow | PDF 页面视图、网格、旋转/插页/删页、缩放 |
| `WordPreviewMixin` | 887 | MainWindow | Word 双栏预览、高亮、增量刷新 |
| `ReviewMixin` | 426 | MainWindow | 复核栏、按位置复核、草稿、页内补查 |
| `ExtractMixin` | 547 | MainWindow | 纵向区域提取、侧栏、回炉打开 |
| `BookmarkMixin` | 341 | MainWindow | 书签面板、书签脱敏、导出写回 |
| `PdfNavigationMixin` | 283 | MainWindow | 翻页、捏合/滚轮、页边翻页 |
| `CropMixin` | 122 | MainWindow | 纵向区域截去 |
| `SettingsActionsMixin` | 460 | MainWindow + SettingsDialog | 规则/关键词/OCR 操作 |
| `SettingsLayoutMixin` | 767 | SettingsDialog | 设置对话框布局密度与响应式 |
| `TemplateActionsMixin` | 110 | WordReplaceRulesDialog | 规则模板导入/导出 |

行数以 v40.4.6 的 Python 源码为准。

### 2.3 共享模块层 — `privacyguard/`

见 §3。依赖方向是单向的：`main.py → privacyguard`。
Word 预览桥已移入 `ui/word_bridge.py`，不再反向导入主程序。独立模块的接口由主窗口实例或信号提供。

### 2.4 外部依赖层

| 依赖 | 用途 | 加载策略 |
|---|---|---|
| PyQt6 / PyQt6-WebEngine | GUI 框架 + Word 预览 | 启动即加载 |
| PyMuPDF (fitz) | PDF 解析、文本搜索、遮罩、净化、加密 | `main.py` 启动时导入 |
| RapidOCR + onnxruntime | 图片/扫描件 OCR（PP-OCRv6，CPU） | **懒加载**，仅 OCR 执行时初始化 |
| OpenCV | 图像处理、印章/签名检测 | `main.py` 启动时导入并设置线程数 |
| python-docx / mammoth / msoffcrypto | Word 解析、预览、加密文档解密 | 启动时已导入 docx 异常类型，预览转换与解密按需加载 |

---

## 3. 模块清单

v40.4.5 的印章与手写复核新增以下模块。未改变 OCR 引擎、打开流程或版本源。

| 模块 | 职责 |
|---|---|
| `ocr/ink_candidates`、`ocr/mark_review` | 有限尺寸的淡红章检测与局部签字栏检查。优先复用已有 OCR 行，输出页面坐标及复核类型 |
| `ocr/enhanced_read` | 仅增强待补读行，防止极淡独立文字的整行遮罩收窄 |
| `utils/pdf_vector_guard` | 矢量相交检查、显示方向单页重建、继承资源处理与成品方向及像素复验 |
| `utils/pdf_source_covers` | 检查已有覆盖与绘制顺序，按屏幕方向保留批注外观，统一裁剪和提取的安全渲染 |
| `utils/pdf_exposure` | 字形之外的可填写表单与替代文字。导出前提示需要纯图的情况，在副本上再次独立核验 |
| `utils/pdf_paint`、`utils/watermark_overlay`、`utils/watermark_table` | 只读采集显示方向上的绘制顺序，区分单元格字段、歪斜格框、分隔线和独立水印。首屏抽查不渲染扫描图 |
| `ink_diagnostics` | 便携包自检，包括原图确认、撤销、重做、导出和线条残留检查 |

### 3.1 `privacyguard/utils/` — 纯函数与基础设施

| 分组 | 文件 | 职责 |
|---|---|---|
| 配置/路径 | `config.py`、`config_recovery.py`、`app_paths.py`、`image_import.py`、`document_source.py`、`document_import.py` | 配置工具（`ConfigManager` 非活动路径）、冻结路径、文档来源 |
| 日志/异常 | `logger.py`、`exceptions.py`、`worker_lifecycle.py` | 统一日志、异常层级、Worker 生命周期 |
| 安全 | `security.py`、`temp_manager.py`、`guarded_regex.py`、`regex_service.py`、`html_sanitize.py`、`license_notice.py` | 路径校验、临时文件、正则子进程超时、HTML 消毒、许可常量 |
| PDF | `helpers_pdf.py`、`pdf_inventory.py`、`pdf_sanitize.py`、`pdf_structure.py`、`pdf_regions.py`、`pdf_navigation.py` | 命中/几何/加密、隐藏部件清点、三档导出策略、引用遍历、区域提取、导航 |
| 扫描件抗水印识别 | `watermark_read`、`watermark_verify`、`watermark_candidates`、`search_watermark` | 扫描按页限制像素和行数，原图复读。搜索只定位 |
| 补查与复核 | `ui/watermark_ocr`、`utils/watermark_proposals` | 复核页面指纹与任务归属，按组去重并更新待确认项。确认前禁止导出补读框 |
| PDF 水印 | `watermark.py`、`watermark_tiles.py`、`watermark_stream.py`、`watermark_edit.py` | cp40 首屏后只读抽查。确认后核对平铺、绘制指令、非目标字形和图形。独立重复文字直接替换工作副本内容流，嵌套表单复制后再改。`PageEdit.commit` 重开时复验页面与旧证号流是否已移除 |
| Word | `helpers_word_rules.py`、`helpers_word_doc.py`、`helpers_word_preview.py`、`word_parts.py`、`word_crypto.py`、`doc_converter.py` | 规则匹配、docx 读写、预览、XML 部件覆盖、解密、格式转换 |
| 扫描和编辑 | `scan_state.py`、`pdf_owner.py`、`pdf_workspace.py`、`pdf_page_edit.py` | 页终态、线程归属、工作台状态、页面编辑事务 |
| 复核与写出 | `pdf_hits.py`、`text_ranges.py`、`pdf_bounds.py`、`pdf_redaction.py`、`pdf_text_integrity.py` | 保护范围合并、组内写字、裁边、邻字检查 |
| Word 定位 | `word_layout.py`、`word_wrap.py` | 原文索引、软换行和替换区间 |
| 导出 | `export_transaction.py`、`export_validation.py` | 临时文件 → 校验 → 原子发布。PDF/Word 逐项复核 |
| 复核/候选 | `review_decisions.py`、`text_candidates.py`、`literal_keywords.py`、`rule_templates.py` | 复核决策持久化、候选几何、字面关键词、模板 |
| UI 辅助 | `helpers_ui.py`、`helpers_bookmark.py`、`toolbar_geometry.py` | 无 Qt 依赖的 UI 计算、书签转换、工具栏几何 |

### 3.2 `privacyguard/ocr/` — OCR 引擎与检测算法

| 文件 | 职责 |
|---|---|
| `base.py` / `manager.py` | 引擎抽象、结果数据结构、引擎管理 |
| `rapidocr.py` | `RapidOCREngine`（懒加载、进程级单例、类级锁、CPU） |
| `model_paths.py` | 三个 ONNX 模型显式本地路径（缺失即报错，不下载） |
| `text_pdf.py` | 文本型 PDF 命中收集、校验位复核（Luhn/USCC/VIN）、坐标应用 |
| `mixed_pdf.py` | 混合 PDF：文本层 + 图片块 OCR + 坐标回映 + 保守整块覆盖 |
| `scan_orientation.py` / `direction_retry.py` | 读取已有行分类结果，按阅读方向分组，必要时在页级预算内复读。原图坐标与转正后的阅读坐标互转 |
| `print_reference.py` | 非默认精度或手写体增强下，按需用未增强图核对印刷体跨行与原有关键词位置，沿用页级预算 |
| `line_wrap.py` / `wrapped_search.py` / `ink_alignment.py` / `scan_lines.py` | 同栏断行候选、成组搜索、图像定位和短行复查 |
| `glyph_bounds.py` / `scan_detail.py` | 在小范围原图上核对笔画和表格线，在同一阅读方向测量后再回到原页 |
| `person_name.py` | 称谓锚定人名（纯规则，默认关闭，零初始化开销） |
| `seal_detection.py` | 印章检测（颜色 + 形状 + 五角星 + OCR 文字多特征评分） |
| `signature_detection.py` | 签名手印（红/黑双路径 + 暖色门控） |
| `financial_candidates.py` | 文本层“银行账号/发票号”候选（复核栏输入） |
| `local_inspection.py` | 本页补查候选 |
| `char_alignment.py` / `pdf_keyword_hits.py` / `search_content.py` | 字符对齐、关键词命中、全文搜索内容 |

### 3.3 `privacyguard/workers/` — 后台线程

所有 Worker 继承 `QThread`，通过 `pyqtSignal` 与 MainWindow 通信。

| 文件 | 职责 | 关键信号 |
|---|---|---|
| `ocr_worker.py` | PDF OCR + 印章 + 签名检测编排 | `finished_signal` / `progress_signal` / `page_result_signal` / `error_signal` |
| `word_worker.py` | Word 智能脱敏 | `progress_signal` / `finished_signal`，后者的 `__scan_meta__` 包含进度、取消及错误类型 |
| `batch_replace_worker.py` | `WordBatchReplaceWorker` 批量 Word 替换 | `progress_signal` / `file_done_signal` / `file_error_signal` / `finished_signal` |
| `search_worker.py` | `DocSearchWorker` 搜索 PDF 文字层和图像，Word 块搜索另走主窗口 | `hit_signal` / `progress_signal` / `finished_signal` / `error_signal` |
| `image_merge.py` | 图片合并 PDF | `progress_signal` / `finished_signal` / `error_signal` |
| `inspection_worker.py` | 单页补查 | `result` / `failed` / QThread 的 `finished` |

### 3.4 `privacyguard/ui/` — UI 组件

| 路径 | 内容 |
|---|---|
| `pdf_preview.py` / `review_preview.py` / `word_bridge.py` | 逻辑尺寸与像素预算、局部放大、选区验证和预览桥 |
| `widgets.py` | `SinglePageCanvas`（QLabel + QPainter 叠加遮罩）、`PdfPreviewScrollArea`、`_ScreenColorPickerOverlay` |
| `wrap_review.py` | 核对当前任务的完整跨行词组、页内容及原件版本。仅提交实际预览的组，共用一个撤销步骤 |
| `watermark_review.py`、`panels/watermark_prompt.py`、`dialogs/watermark_progress.py` | 首屏完成后由 Qt 定时器分次抽查，顶部询问。确认后检查全文、允许取消，成功后共用一次撤销。详见[水印复验](docs/current/RELEASE_AUDIT_20261228_V4043.md) |
| `direction_review.py` / `dialogs/direction_review_dialog.py` | 只渲染当前预览。用户明确选定旋转后才通过 `PageEdit` 改动工作副本，批量操作只采用方向明确的整页建议 |
| `dialogs/`（as of v40.4.6，16 个模块） | Settings / TraceClean / WordReplaceRules / ImageList / Feedback / Donate / ManualRegion / Encrypt / PasswordOpen / PdfExportOptions / PdfExportProgress / BatchFilePlan / WordCoverage / WrapReview / DirectionReview / WatermarkProgress |
| `panels/` | `ExtractSidePanel`、`BookmarkSidePanel`、`RedactionReviewPanel`、`WatermarkPrompt`（独立 QWidget，信号解耦） |
| 空间与命令 | panels/workspace_header.py 保留系统窗口，toolbar_actions.py 负责按钮与收纳，panels/document_bar.py 保留单独导航区 |
| PDF 侧栏 | panels/page_rail.py 只渲染可见缩略图并按当前遮罩叠绘，panels/review_list.py 保存复核定位入口。panels/region_context.py 管理提取及截去双栏的视口边距 |
| 表单和 Word | dialogs/dialog_chrome.py、dialogs/form_chrome.py 负责弹窗控件。word_workspace.py 和 word_presentation.py 负责对比与批量布局。业务仍由原来的文档和工作线程处理 |
| `panels/home_page.py`、`dialogs/home_qr.py` | 清风蓝首页、原文件分流信号、双码本地校验和放大 |
| `office_style.py`、`toolbar_actions.py` | 语义按钮、弹窗尺寸、顶栏测量和菜单收纳。详见[设计规范](docs/UI_DESIGN.md) |
| `extract_preview.py`、`panels/extract_side_panel.py` | 连续结果页、片段选区、导航、目标提示与浮动操作 |
| `panels/document_bar.py`、`panels/crop_preview.py` | 工作台底栏、复用画布的截去预览与拼接示意 |
| `workbench_layout.py`、`workbench_styles.py` | 工作台 DPI、控件布局和局部样式 |
| `word_open.py` | 导入、解密与旧格式转换。打开失败保留原工作台，另存时同时核对原件与工作副本 |
| `document_export.py` | 保存范围和权限确认，成功反馈与释放资源。PDF 交给 `utils/pdf_export.py` 的独立工作副本 |
| `mixins/` | 见 §2.2 |
| `office_style.py` | 补充弹窗的共享浅色样式 |
| `word_preview_resources.py` | 仅首次打开 Word 才建立私有预览，检查导航、拦截外部资源和核对页面就绪。切回 PDF 后释放页面 |

### 3.5 顶层业务模块

| 文件 | 职责 |
|---|---|
| `report.py` | 脱敏报告纯函数（规则分类 + 逐页详情） |
| `session_store.py` | 会话恢复（崩溃安全的遮罩草稿 + doc-bytes 快照） |
| `trace_cleaner.py` | 清理使用痕迹（白名单 realpath 守卫） |
| `diagnostics.py` | 离线自检（网络禁用、隐藏内容、导出校验等） |

---

## 4. 关键设计决策

### 4.1 版本源单一化

```
version.txt ──► main.py (read_app_version)
            ──► privacyguard.__version__ (_read_version)
            ──► packaging/windows/config/version_info.txt（由脚本生成）
```

CI 校验四处一致。禁止硬编码版本号、禁止手改 `version_info.txt`。

### 4.2 配置双路径

- 运行时使用 `main.py` 的 `SimpleConfig`。
- `privacyguard/utils/config.py` 的 `ConfigManager` 不是活动路径，主要被测试引用。
- 新增嵌套配置键必须登记 `main.py` 的 `_CONFIG_BACKFILL_KEYS`（只补缺失、
  不覆盖用户值）。否则老用户升级后两套配置不一致，打包门禁失败。
- `config_recovery.py` 为两条路径共用的读取和保存逻辑。启动补默认值，遇到损坏配置保留原件，后续保存改写后备文件。本地 `config.json` 不入库。

### 4.3 OCR 懒加载

- `privacyguard` 包导入是懒加载。
- RapidOCR 只在实际 OCR 执行时初始化。
- 禁止在 `privacyguard/__init__.py` 或 `workers/__init__.py` 加包级 eager 导入。

### 4.4 混合 PDF 处理

混合页不能当纯文本或纯扫描处理。活动路径：

1. 文本层命中收集
2. 从 `page.get_text("dict")` 取图块。常规门槛为宽高各 24 点、面积 400 平方点。对细长条中的小字放宽高度。图块数量和像素预算超限需要复核。
3. 有字层时仍扫描合格图块。无字、无合格图块且有内容流时使用整页。
4. 按实际渲染区域回映坐标。局部投影核对墨迹和数字间距，无法可靠定位时标记复核。
5. 合并去重，记录各页终态。解析、渲染和识别失败要与零命中区分。搜索和补查也要核对失败页。

共享逻辑在 `privacyguard/ocr/mixed_pdf.py`。主窗口通过 `PdfOwner` 串行访问 PyMuPDF。后台做 OCR 推理，退出前取消排队的文档请求，避免主线程和工作线程互等。

### 4.5 统一日志

`privacyguard/utils/logger.py`：幂等初始化、控制台 + 文件滚动、
`PG_LOG_LEVEL` 控制级别。命中字符串在日志中做首尾掩码。

### 4.6 撤销重做

- 快照栈深度 20，遮罩编辑与页面结构操作共享同一栈。
- 文档基线与遮罩历史分开。同一版面复用结构字节，编辑副本重开核验后再切换，同步书签、复核及草稿状态。页序变化清空旧搜索定位。
- `Ctrl+Z` / `Ctrl+Y`。

### 4.7 导出事务与三档策略（v40.2.8 / v40.3.0）

- 临时文件写在目标同目录（0600）→ 保存 → 重开逐项校验 →
  fsync → 校验目标与父目录身份 → `os.replace` 原子发布。
- 三档策略：`preserve`（默认，保持版式）、`sanitize`（删 XMP/Info/JS/附件/
  OpenAction，重建书签）、`raster`（纯图重建，丢失文字层）。
- `sanitize` 遇到表单/图层/隐藏文字/结构/签名时拒绝执行，要求改用纯图。
- 临时文件重开后，`export_validation.py` 对比页结构、书签、加密与已标记区域内的文字。
  检出额外文字时，普通 PDF 导出提供“返回复核”和“仍然导出”。
  对可比的文字层检查漏写、邻字和遮罩位置。纯图另查新页图片像素。检查范围依赖已发现的目标，无法证明原件没有其他敏感内容。

### 4.8 复核与候选（v40.3）

- 复核栏（`RedactionReviewPanel`）按位置列出规则命中、手工遮罩与候选，
  支持定位、确认/排除、撤销，决策持久化到草稿。
- 低置信内容（账票字段、本页补查）只作为候选，不自动遮罩。
- 同栏断行按一个候选、两个或多个实际矩形处理。未确认不进入有效遮罩，确认后联动撤销和排除，覆盖所有分段，替换写一次。
- `wrap_review.py` 只把本次扫描中属于同一规则、替换相同且无冲突的完整关键词组送到预览。每次展示一至两组。确认时先校验原件、文档代次、页面和标记，再整批提交并记一次撤销。其他候选仍留在复核栏。

### 4.9 正则安全

- 用户自定义正则可在受控子进程中执行并限时（`guarded_regex.py`）。
- 历史自定义扫描正则不在该保护范围，文档已提示避免复杂规则。

### 4.10 许可与署名

- 版权声明由 `scripts/license_headers.py` 统一插入，测试与打包双重校验。
- 版权人、许可名称、链接只在 `privacyguard/utils/license_notice.py` 定义。

---

## 5. 核心数据流

### 5.1 PDF 智能脱敏、复核和导出

```text
原件核对 → 工作台文档 → 文字层、整页图或局部图
                           ↓
             原始字符坐标、行序与图块编号
                           ↓
     同行完整命中 + 跨行候选（位置成组，等待确认）
                           ↓
    规则与手工范围合并 → 历史快照、复核决定、草稿
                           ↓
     保存副本 → 清理及遮罩 → 一次替换 → 成品重开
                           ↓
    内容疑点供用户决定，结构核验通过后原子发布
```

工作人员可继续使用原入口。查找只定位，不做遮罩。确认跨行时不用同时圈住两行的其他内容。相同文字关联操作也须基于整组。图片导入在临时工作区转换，另存由用户指定位置。

### 5.2 Word 脱敏

1. 解密或转换后扫描 XML 部件。段落和原始字符索引由预览、查找、规则、批量和写出共用。
2. 在预览副本加入临时段落标记。JS 按 Unicode 码点和文本节点回传，桥接校验会话、段落、位置和原文。图片不会被高亮逻辑替换成普通文字。
3. 同段软换行在查找视图可连接，映回实际文本节点时保留换行。不同段落、表格单元、分页和分栏分开处理。
4. 按保护并集合并文字区间，保存 DOCX 后核验。图片中的字不自动处理，导出和批量结果要提示。冲突、失败、未配置、未开始和零命中分开记录。

---

## 6. 扩展规则

| 新增内容 | 放置位置 | 要求 |
|---|---|---|
| Worker | `privacyguard/workers/xxx_worker.py` | `pyqtSignal` 通信；MainWindow 只接线 |
| Dialog | `privacyguard/ui/dialogs/xxx_dialog.py` | 构造参数进、信号/属性出 |
| Panel | `privacyguard/ui/panels/xxx_panel.py` | 独立 QWidget，信号交互 |
| 纯逻辑 | `privacyguard/utils/` 或 `privacyguard/ocr/` | 独立单元测试 |
| Mixin | `privacyguard/ui/mixins/xxx_mixin.py` | 仅限深度耦合；docstring 写契约 |
| 服务编排 | `privacyguard/services/`（如需） | 不依赖 Qt，可单测 |

新增入口只接线。职责分离、负向测试、超限处理和文件放置见[统一规程 §2–4](docs/AI_COLLABORATION.md)。`scripts/check_architecture.py` 在开发和 CI 阶段使用标准库解析语法树，不进入应用启动路径。已超限条目按具体作用域记录在 `scripts/architecture_limits.json`。

PDF 导出时，已有黑框与多段待涂黑批注分别处理。只有几何及外观一致时才按段写出。只要存在实际遮盖，就在导出副本里解析页面继承，解除父节点上未用的旧资源，保留其他页面实际使用的内容。去水印先保护与多处字段稳定配对的文字，按组核对其余绘制；真实独立叠印仍须验证。本机复查记录列出限制。

---

## 7. 测试架构

```
tests/
├── unit/          # 默认回归，含架构、贡献工具、PDF 共享资源及水印表格保护
├── integration/   # 实际 MainWindow 的导航与水印验证
└── legacy/        # 只留历史
```

- 标准库 `unittest`，离屏 GUI 设 `QT_QPA_PLATFORM=offscreen`。导航和水印的子进程在主回归各计一项，不重复累计。
- Windows 与 macOS 使用 Python 3.11 跑结构、Ruff、编译、回归、许可和版本验证。独立执行 `--self-test`，便携构建还要解压复验。脚本见 [测试指南](docs/guides/TESTING_GUIDE.md)。

- `scripts/evaluate_ocr_geometry.py` 与 `scripts/evaluate_ocr_overprint.py` 用合成页分别核对目标和邻字，不把 OCR 命中数当作像素覆盖率。

---

## 8. 文档与协作路由

| 需要什么 | 读哪里 |
|---|---|
| 协作规程（读取顺序/存放/交接） | `docs/AI_COLLABORATION.md` |
| 交接现场 | `docs/current/HANDOFF.md` |
| 当前状态 | `docs/current/STATUS.md` 顶部 |
| 变更日志 | `docs/current/DEV_LOG.md` 最新 |
| 改进候选（待决策） | `docs/current/IMPROVEMENT_PLAN_20261212.md` |
| 发布检查 | `docs/current/RELEASE_CHECKLIST.md` |
| 安全边界 | `SECURITY.md`、`docs/current/RELEASE_AUDIT_20261024.md` |
| 打包 | `docs/packaging/README.md` |

---

## 9. v40.4.7 的边界

- 水印抽查受页数、内容流、嵌套图层与耗时限制。复杂或已融入扫描底图的内容可能保留。去水印不代表完成脱敏。
- 默认保留版式时，文档属性或裁边外内容仍可能存在，交付前核对隐藏信息。清理模式只处理支持的部件。
- 同栏相邻行、同源图块、同一阅读方向才考虑拼接。显式关键词在左边对齐、旁行支持的情况下可以补查长短不一的行尾，仅生成待确认候选。分栏、表格、旋转排版和扫描模糊可能漏检。校验位失败的疑似号码不能假设已遮。
- OCR 不增加模型。红印、密排和笔画相接时可能盖到旁字。Word 图片需另行处理。
- 主窗口只编排工作台，部分保存流程和长页渲染仍占用界面线程。布局与导出、撤销分开维护。主题、依赖升级和更长期的工程任务见[改进清单](docs/current/IMPROVEMENT_PLAN_20261212.md)。
- 变更已有对应回归。验收范围见[当前状态](docs/current/STATUS.md)，历史缺陷可对照[原始审查](docs/current/INDEPENDENT_AUDIT_20261226.md)。

---

## 10. 演进记录

| 里程碑 | 时间 | 变更 |
|---|---|---|
| v36.5 模块化拆分 | 2026-02 | 从 `main.py` 提取 `privacyguard/` 包 |
| v37.8.11 安全审计 + 重构 | 2026-08-01 | `main.py` 16,702→9,271 行；印章/签名算法外提；统一日志 |
| v40.0 提取/截去/书签 | 2026-09 | 新 Mixin 与侧栏；`main.py` 回升至约 9.8k 行 |
| v40.1.4–v40.2.6 | 2026-08–11 | 四维审计、主页重设计、人名规则、`main.py` 至 10,259 行 |
| v40.2.8 / v40.3.0 | 2026-11 | 导出校验 + 原子发布；净化/纯图策略；复核栏与候选；模板与逐文件计划 |
| v40.3.7 | 2026-12 | 跨平台手势、扫描清理、许可署名强化（版本号不变） |
| v40.4.0 | 2026-12 | 跨行复核、遮罩并集、页面编辑事务、预览映射、线程与成品验证 |
| v40.4.1 | 2026-12 | 扫描件短行补查、跨行预览确认、便携包清理与扫描页自检 |
| v40.4.6 | 2026-12 | 平铺证号水印、纸面外副本和旧对象复验 |
| v40.4.7 | 2026-12 | 清风蓝与经典外观。仅 UI 组件差异，提取、截去、文档保护和验收脚本共享 |
| v40.4.5 | 2026-12 | 签字、印章、手印复核，倾斜图片和绘图导出检查 |
| v40.4.4 | 2026-12 | 抗水印补查、待确认项更新与导出复验 |
| v40.4.3 | 2026-12 | 首屏后抽查水印、用户确认、工作副本逐页复验及撤销 |
| v40.4.2 | 2026-12 | 分方向处理扫描图片、原图定位、斜行及不齐行尾复核、手动转正和导出检查 |
| 文档治理 | 2026-12-12 | 本文件重写；新增协作规程、交接文件、改进评估计划 |

---

## 11. 文档维护规则

- 本文件中的行数、文件数、测试数都带 `as of vX.Y.Z`；版本变化时由发布流程更新。
- 新增/移动模块必须同步本文 §3 与 `docs/current/PROJECT_STRUCTURE.md`。
- 文档与代码冲突时以代码为准，并在 `DEV_LOG.md` 记录修正。
- 协作与交接细节不在本文重复，见 `docs/AI_COLLABORATION.md`。
