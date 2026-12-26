# 架构说明 | PrivacyGuard 脱敏卫士

> 本文档描述 PrivacyGuard 的分层架构、模块职责、关键设计决策与扩展规则。
> 编码前必读 [AGENTS.md](AGENTS.md)（开发指南，单一事实来源）、
> [CONTRIBUTING.md](CONTRIBUTING.md)（贡献流程）与
> [docs/AI_COLLABORATION.md](docs/AI_COLLABORATION.md)（多 AI / 多机协作规程）。

最后更新：2026-12-26 ｜ 当前基线：v40.3.7 ｜
`main.py` 10,259 行 ｜ `privacyguard/` 97 个文件 / 20,723 行（as of v40.3.7）

---

## 1. 总体架构

PrivacyGuard 是单进程桌面应用，采用**协调器 + 共享模块包**的分层架构。

```
┌─────────────────────────────────────────────────────────────┐
│  main.py — MainWindow 协调器（10,259 行，as of v40.3.7）      │
│  ┌─────────────┬──────────────┬───────────────────────────┐ │
│  │ UI 构建/布局  │ 文件/模式协调  │ OCR 编排/撤销重做/会话草稿  │ │
│  └─────────────┴──────────────┴───────────────────────────┘ │
│         │ Mixin 接入            │ 实例化 + 信号接线           │
│         ▼                      ▼                            │
│  ┌──────────────────────┐   ┌──────────────┐                │
│  │ 8 个 MainWindow Mixin │   │ WebViewBridge│ JS-Python 桥接  │
│  └──────────────────────┘   └──────────────┘                │
└─────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  privacyguard/ — 共享模块包（97 文件 / 20,723 行）             │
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

`main.py` 顶层只有六个类（as of v40.3.7）：

| 类 | 职责 |
|---|---|
| `SimpleConfig` | 运行时配置（模块级单例 `config`），含老配置回填 `_CONFIG_BACKFILL_KEYS` |
| `OCRWorker(_ModularOCRWorker)` | 薄兼容包装，算法在 `privacyguard/ocr/` |
| `_RegionOCRWorker(QThread)` | 局部区域 OCR（框选后识别） |
| `WebViewBridge(QObject)` | Word 预览 JS-Python 桥接（增删遮罩、滚动同步） |
| `WordWorker(_ModularWordWorker)` | 薄兼容包装，算法在 `workers/word_worker.py` |
| `MainWindow(...)` | 主窗口协调器，继承 8 个 Mixin + `QMainWindow` |

`MainWindow` 的职责域：

| 职责域 | 说明 |
|---|---|
| UI 构建 | 工具栏、密度布局、主题、响应式适配、首页 |
| 流程协调 | 文件打开/关闭、PDF/Word 模式切换 |
| Worker 编排 | 实例化 OCR/Word/Search 等 Worker，接线信号槽 |
| 状态管理 | 撤销重做栈、会话草稿、配置读写、复核状态 |
| JS 桥接 | 持有 `WebViewBridge`，处理 Word 预览交互 |

**铁律**：`main.py` 只允许新增信号接线、菜单/工具栏按钮、快捷键绑定、
对独立模块的调用编排。

### 2.2 Mixin 层 — `privacyguard/ui/mixins/`

Mixin 仅用于“与宿主窗口状态深度耦合、无法用信号解耦”的场景。
每个 Mixin 必须在类 docstring 写明接口契约（需要宿主提供哪些属性和方法）。
**注意：契约只是文字，没有静态检查**，新增 Mixin 前先考虑独立 Panel/Worker。

| Mixin | 行数 | 宿主 | 职责 |
|---|---|---|---|
| `PageViewMixin` | 778 | MainWindow | PDF 页面视图、网格、旋转/插页/删页、缩放 |
| `WordPreviewMixin` | 947 | MainWindow | Word 双栏预览、高亮、增量刷新 |
| `ReviewMixin` | 361 | MainWindow | 复核栏、按位置复核、草稿、页内补查 |
| `ExtractMixin` | 517 | MainWindow | 纵向区域提取、侧栏、回炉打开 |
| `BookmarkMixin` | 328 | MainWindow | 书签面板、书签脱敏、导出写回 |
| `PdfNavigationMixin` | 236 | MainWindow | 翻页、捏合/滚轮、页边翻页 |
| `CropMixin` | 119 | MainWindow | 纵向区域截去 |
| `SettingsActionsMixin` | 454 | MainWindow + SettingsDialog | 规则/关键词/OCR 操作 |
| `SettingsLayoutMixin` | 767 | SettingsDialog | 设置对话框布局密度与响应式 |
| `TemplateActionsMixin` | 110 | WordReplaceRulesDialog | 规则模板导入/导出 |

行数为 as of v40.3.7。

### 2.3 共享模块层 — `privacyguard/`

见 §3。依赖方向是单向的：`main.py → privacyguard`。
例外：`ui/mixins/word_preview_mixin.py` 在函数内 `from main import WebViewBridge`
（延迟导入规避循环依赖）。这是已知的技术债，新增代码不要效仿。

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

### 3.1 `privacyguard/utils/` — 纯函数与基础设施

| 分组 | 文件 | 职责 |
|---|---|---|
| 配置/路径 | `config.py`、`app_paths.py`、`document_source.py`、`document_import.py` | 配置工具（`ConfigManager` 非活动路径）、冻结路径、文档来源 |
| 日志/异常 | `logger.py`、`exceptions.py`、`worker_lifecycle.py` | 统一日志、异常层级、Worker 生命周期 |
| 安全 | `security.py`、`temp_manager.py`、`guarded_regex.py`、`regex_service.py`、`html_sanitize.py`、`license_notice.py` | 路径校验、临时文件、正则子进程超时、HTML 消毒、许可常量 |
| PDF | `helpers_pdf.py`、`pdf_inventory.py`、`pdf_sanitize.py`、`pdf_structure.py`、`pdf_regions.py`、`pdf_navigation.py`、`watermark.py` | 命中/几何/加密、隐藏部件清点、三档导出策略、引用遍历、区域提取、导航、水印 |
| Word | `helpers_word_rules.py`、`helpers_word_doc.py`、`helpers_word_preview.py`、`word_parts.py`、`word_crypto.py`、`doc_converter.py` | 规则匹配、docx 读写、预览、XML 部件覆盖、解密、格式转换 |
| 导出 | `export_transaction.py`、`export_validation.py` | 临时文件 → 校验 → 原子发布；PDF/Word 逐项复核 |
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
| `ocr_worker.py`（1,376 行） | PDF OCR + 印章 + 签名检测编排 | `finished_signal` / `progress_signal` / `page_result_signal` / `error_signal` |
| `word_worker.py` | Word 智能脱敏 | `progress_signal` / `finished_signal`，后者的 `__scan_meta__` 包含进度、取消及错误类型 |
| `batch_replace_worker.py` | `WordBatchReplaceWorker` 批量 Word 替换 | `progress_signal` / `file_done_signal` / `file_error_signal` / `finished_signal` |
| `search_worker.py` | `DocSearchWorker` 搜索 PDF 文字层和图像，Word 块搜索另走主窗口 | `hit_signal` / `progress_signal` / `finished_signal` / `error_signal` |
| `image_merge.py` | 图片合并 PDF | `progress_signal` / `finished_signal` / `error_signal` |
| `inspection_worker.py` | 单页补查 | `result` / `failed` / QThread 的 `finished` |

### 3.4 `privacyguard/ui/` — UI 组件

| 路径 | 内容 |
|---|---|
| `widgets.py` | `SinglePageCanvas`（QLabel + QPainter 叠加遮罩）、`PdfPreviewScrollArea`、`_ScreenColorPickerOverlay` |
| `dialogs/`（13 个模块） | Settings / TraceClean / WordReplaceRules / ImageList / Feedback / Donate / ManualRegion / Encrypt / PasswordOpen / PdfExportOptions / PdfExportProgress / BatchFilePlan / WordCoverage |
| `panels/` | `ExtractSidePanel`、`BookmarkSidePanel`、`RedactionReviewPanel`（独立 QWidget，信号解耦） |
| `mixins/` | 见 §2.2 |
| `office_style.py` | 补充弹窗的共享浅色样式 |
| `word_preview_resources.py` | Word 预览的私有 WebEngine scheme、请求拦截、导航限制 |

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

CI 校验四处一致；禁止硬编码版本号、禁止手改 `version_info.txt`。

### 4.2 配置双路径

- 运行时使用 `main.py` 的 `SimpleConfig`。
- `privacyguard/utils/config.py` 的 `ConfigManager` 不是活动路径，主要被测试引用。
- 新增嵌套配置键必须登记 `main.py` 的 `_CONFIG_BACKFILL_KEYS`（只补缺失、
  不覆盖用户值）；否则老用户升级后两套配置不一致，打包门禁失败。
- `config.json` 是本地运行配置（git-ignored），仓库只保留模板。

### 4.3 OCR 懒加载

- `privacyguard` 包导入是懒加载。
- RapidOCR 只在实际 OCR 执行时初始化。
- 禁止在 `privacyguard/__init__.py` 或 `workers/__init__.py` 加包级 eager 导入。

### 4.4 混合 PDF 处理

混合页不能当纯文本或纯扫描处理。活动路径：

1. 文本层命中收集
2. `page.get_text("dict")` 发现嵌入图片块。默认过滤宽或高小于 24 点、面积小于 400 平方点的块。无文字、无合格图片块且有内容流时，扫描器回退到整页
3. 图片块 OCR
4. 局部 OCR box 偏移回页面坐标
5. 合并去重。普通规则下，部分渲染和识别错误会触发小块整块覆盖。超过页面面积 30% 或只用关键词的失败回调会抛出异常。低对比度检查存在吞掉该异常的路径，详见[实测记录](docs/current/INDEPENDENT_AUDIT_20261226.md)

共享逻辑在 `privacyguard/ocr/mixed_pdf.py`。

### 4.5 统一日志

`privacyguard/utils/logger.py`：幂等初始化、控制台 + 文件滚动、
`PG_LOG_LEVEL` 控制级别；命中字符串在日志中做首尾掩码。

### 4.6 撤销重做

- 快照栈深度 20，遮罩编辑与页面结构操作共享同一栈。
- doc-bytes 快照可恢复已删除页面。
- `Ctrl+Z` / `Ctrl+Y`。

### 4.7 导出事务与三档策略（v40.2.8 / v40.3.0）

- 临时文件写在目标同目录（0600）→ 保存 → 重开逐项校验 →
  fsync → 校验目标与父目录身份 → `os.replace` 原子发布。
- 三档策略：`preserve`（默认，保持版式）、`sanitize`（删 XMP/Info/JS/附件/
  OpenAction，重建书签）、`raster`（纯图重建，丢失文字层）。
- `sanitize` 遇到表单/图层/隐藏文字/结构/签名时拒绝执行，要求改用纯图。
- 临时文件重开后，`export_validation.py` 对比页结构、书签、加密与已标记区域内的文字。
  检出额外文字时，普通 PDF 导出提供“返回复核”和“仍然导出”。
  这项检查不覆盖未命中的位置、图像中的残字、邻字被删或漏写的替换词。

### 4.8 复核与候选（v40.3）

- 复核栏（`RedactionReviewPanel`）按位置列出规则命中、手工遮罩与候选，
  支持定位、确认/排除、撤销，决策持久化到草稿。
- 低置信内容（账票字段、本页补查）只作为候选，不自动遮罩。
- 这是后续任何“检测增强”的推荐接入点：**模型或启发式只产出候选**。

### 4.9 正则安全

- 用户自定义正则可在受控子进程中执行并限时（`guarded_regex.py`）。
- 历史自定义扫描正则不在该保护范围，文档已提示避免复杂规则。

### 4.10 许可与署名

- 版权声明由 `scripts/license_headers.py` 统一插入，测试与打包双重校验。
- 版权人、许可名称、链接只在 `privacyguard/utils/license_notice.py` 定义。

---

## 5. 核心数据流

### 5.1 PDF 智能脱敏 → 复核 → 导出

```
打开 PDF → MainWindow 渲染页面（SinglePageCanvas / 网格）
   │
   ▼ 点击“智能脱敏”
OCRWorker(QThread)
   ├─ 文本型页：pdf_keyword_hits 按行定位完整关键词，text_pdf 处理正则及校验位
   ├─ 扫描/图片页：预处理 → RapidOCR → 框收缩/边界
   ├─ 混合页：mixed_pdf 合并文本层与图片块
   ├─ 印章：seal_detection
   └─ 签名手印：signature_detection
   │ page_result_signal(页码, 矩形列表)
   ▼
MainWindow 应用偏移/渲染遮罩 → 入撤销栈 → 可进复核栏逐条确认
   │
   ▼ 导出
choose_pdf_export_policy（preserve / sanitize / raster）
   → prepare_pdf_output
   → AtomicExport：临时文件 → 重开校验（几何/TOC/加密/遮罩区文字）
   → 原子提交 → 报告（report.py）
```

### 5.2 Word 脱敏

```
打开 .docx/.doc → doc_converter 转 .docx（旧格式）
   → WordPreviewMixin 双栏：mammoth → 消毒 HTML → QWebEngineView
   → 规则/关键词/手动 → WordWorker 或同步处理（ocr 键存自动结果，Word 图片不做 OCR）
   → word_parts 覆盖正文/表格/页眉页脚/脚注尾注/批注/文本框/
     隐藏文字/修订/字段/属性
   → 增量刷新右侧预览（data-key 局部替换）
   → 导出：save_verified_docx 逐 part 复核后原子提交
```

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

判断标准：超过 50 行且不是 UI 布局代码，几乎一定不该写在 `main.py`。

---

## 7. 测试架构

```
tests/
├── unit/          # 70 文件 / 908 项（as of v40.3.7），参与 discover
├── integration/   # 3 文件 / 16 项，含一处真实 MainWindow 实例化
└── legacy/        # 2 文件 / 34 项，归档不参与 discover
```

- 框架：标准库 `unittest`；GUI 用 `QT_QPA_PLATFORM=offscreen`。
- 回归入口：`scripts/run_regression.ps1` / `.sh`（compileall + discover）。
- CI：Windows + macOS 矩阵，Python 3.11，ruff + compileall + unittest +
  版本一致性。
- `tests/unit/test_pdf_navigation.py` 从默认回归中以子进程运行导航集成套件，汇总时计为一项。
- `privacyguard/diagnostics.py::_verify_scan_completion` 在 `--self-test` 中用真窗口执行
  打开、扫描、导出、重开和源文件核对。普通 CI 的 unittest 步骤不单独执行这段自检。
  已有自检检查图像页有命中，未逐像素核对最终输出中的目标和邻字。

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

## 9. 已知边界与差距（as of v40.3.7）

这些是事实记录，不代表已排期；是否处理见改进计划。

- **导出默认保留元数据**：只有 Info/XMP 时静默走 `preserve`，属性随文件外发（P1）。
- **校验位失败即丢弃**：OCR 错字可能导致真实卡号漏遮（P2）。
- **高分屏渲染**：未乘设备像素比，150% 缩放下页面发虚（P3）。
- **主题**：`auto` 配置未生效，深色为死代码（P5）。
- **检测能力**：人名/机构为纯规则；按用户 2026-12-10 决策，不接入模型（P8 搁置）。
- **运行时**：当前发布环境为 Python 3.11，`requirements.txt` 固定 PyMuPDF 1.27.1。升级评估见 P7d/P7e。
- **工程化**：无 `pyproject.toml`/锁文件、无依赖漏洞扫描、无类型检查（P7a–c）。
- **架构**：`main.py` 约 1 万行，导出编排仍在 UI 层（P6）。
- **测试**：需把已有冒烟和取消、撤销、重叠、换行、Word 选区等用例接入常规验证。
  复现条件、适用范围与优先级见[独立审查](docs/current/INDEPENDENT_AUDIT_20261226.md)。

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
| 文档治理 | 2026-12-12 | 本文件重写；新增协作规程、交接文件、改进评估计划 |

---

## 11. 文档维护规则

- 本文件中的行数、文件数、测试数都带 `as of vX.Y.Z`；版本变化时由发布流程更新。
- 新增/移动模块必须同步本文 §3 与 `docs/current/PROJECT_STRUCTURE.md`。
- 文档与代码冲突时以代码为准，并在 `DEV_LOG.md` 记录修正。
- 协作与交接细节不在本文重复，见 `docs/AI_COLLABORATION.md`。
