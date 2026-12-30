# AGENTS.md

This file is the primary development guide for Codex and other coding agents working in this repository.

---

## Project Overview

**Project**: PrivacyGuard 脱敏卫士  
**Current Version**: v40.4.7
**Last Updated**: 2026-12-31

所有协作者共用此入口。先按下方 Read First 查现场，再执行[协作与存放规程](docs/AI_COLLABORATION.md)。开发前按下列记录核对本轮边界。

v40.4.7 见[双平台复验](docs/current/RELEASE_AUDIT_20261230_V4047.md)。此前清风蓝桌面试用见[七阶段复验](docs/current/SKY_DESKTOP_AUDIT_20261230.md)，上一版见[初版记录](docs/current/BLUE_UI_AUDIT_20261230.md)。所有界面改动遵守[统一设计规范](docs/UI_DESIGN.md)。PDF 顶栏始终保留提取和截去，主文档与原文提取的导出分开验证。

首页本地变更见[薄荷绿首页与双码](docs/current/MINT_HOME_AUDIT_20261230.md)。

Windows 本地试用基线先读[七阶段复验](docs/current/SAFETY_SLIM_AUDIT_20261230.md)和[后续安全复查](docs/current/RECHECK_AUDIT_20261230.md)。旧试用包存在共享资源残留和浅色状态误删的已知风险。正式发布状态以交接和发布记录为准。

开发前先读[平铺水印与页外核对](docs/current/RELEASE_AUDIT_20261229_V4046.md)。

再读[印章、签字与导出复验](docs/current/RELEASE_AUDIT_20261229_V4045.md)。图形和字词独立复核，淡章与笔迹建议须看原图确认。验证导出时同时核查绘图路径、邻字、像素和原件。

开发前阅读[交接现场](docs/current/HANDOFF.md)和[抗水印复验](docs/current/RELEASE_AUDIT_20261228_V4044.md)。首屏后限量抽查，不在打开时启动 OCR。手动检查与确认后的处理均须核对正文、图形和工作副本，保留撤销及原件保护。

回退用正式标签 [v40.4.6](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.6)。Precision-Test、Orientation-Test、Watermark-Preview、OCR-Watermark-Test、Ink-Test、Watermark-Tile-Test 为历史试用包，勿替代正式发布附件。

开发前先读 [整改与复验记录](docs/current/REMEDIATION_RESULTS_20261226.md)，原始问题见 [独立审查](docs/current/INDEPENDENT_AUDIT_20261226.md)。

**Status**: v40.4.7，确认去水印时核对平铺与页外副本，无法确认时保留并提示。签字与淡章核对原图后再确认，导出清除遮罩下的绘图路径并复验。两个便携包及校验文件使用同一标签。补读只在 OCR 时执行，新增位置原图确认后生效，恢复排除项须重新确认。跨行姓名、关键词和手机号按一次命中分段复核，保留原来的单行入口。扫描块按阅读方向定位并映回原页，仅明确确认才旋转工作副本。PDF 编辑后校验再切换，工作台用单一线程处理 PyMuPDF 调用。Word 预览和导出按 XML 位置对应。RapidOCR 3.9.2 和既有模型保持不变，字符候选仍默认关闭。回退版本保留 v40.3.7，Windows 独立标签 `v40.3.7-windows`，v40.2.3 Windows 包仍不可分发。GPL-3.0-only、署名、NOTICE 和分阶段协作流程保持不变。

PrivacyGuard 是 Python + PyQt6 离线桌面应用。能力与检查点见 [AGENT_CONTEXT](docs/current/AGENT_CONTEXT.md)，结构和调用边界见 [ARCHITECTURE](ARCHITECTURE.md)。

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
- 最新黑框、原图、表格及规则复查 → `docs/current/RECHECK_AUDIT_20261230.md`
- Independent functional audit / reproducible defects / PDF line wrapping → `docs/current/INDEPENDENT_AUDIT_20261226.md`
- Local Windows scan directions / rotation / pixel checks → `docs/current/SCAN_ORIENTATION_TEST_20261227.md`
- Earlier release audit / portable artifact → `docs/current/RELEASE_AUDIT_20261024.md`

---

## Multi-agent collaboration（多 AI / 多机协作）

1. 开始前确认实际分支、提交、工作区与暂存区。由整合人分配文件和共享接口。多人共用目录时一文件一位写入者，其他人只读。优先独立工作树。
2. 用户文件只读、保留回退点。不要 stash、reset、checkout、clean 未知改动。不得强推、合并本机归档 main 与发布线，或根据历史指引直接同步。
3. 对照 [协作规程 §2–4](docs/AI_COLLABORATION.md) 选择职责、位置和验收。修复先复现，新增能力先列接口和退出方式。跨模块合入后重跑全量。
4. 禁止在根目录堆放临时资料。显式分文件暂存，核查隐私。每批变更由整合人更新 DEV_LOG 首条和 HANDOFF，交接中区分本地、已验证和已发布。
5. 如果规程不适用，记录原因及更安全的替代方案，单列规程变更并复查。不能为通过检查自行放宽保护、删除断言或覆盖现有证据。

## Current Technical Reality (key constraints — keep in root)

### Main architecture

主窗只协调工作流。当前入口、核心对象和模块职责见 [架构图](ARCHITECTURE.md) 与 [项目目录](docs/current/PROJECT_STRUCTURE.md)。运行时采用单一工作台 PDF 所有者、独立工作副本与临时文件复验。新增功能沿现有入口接入，禁止新增绕过校验的保存通道。

### Architecture rules for new features（铁律）

**新功能必须作为独立模块开发，禁止直接往 main.py 添加方法。**

具体规则：

1. **新 Worker**（后台线程）→ 放入 `privacyguard/workers/xxx_worker.py`，
   通过 pyqtSignal 与 MainWindow 通信，MainWindow 仅负责实例化和接线。
2. **新 Dialog**（弹窗）→ 放入 `privacyguard/ui/dialogs/xxx_dialog.py`，
   通过构造参数接收数据、通过信号或属性返回结果。
3. **新 UI 面板/功能域**（如独立的复核面板）→ 创建独立 QWidget 子类
   放入 `privacyguard/ui/panels/xxx_panel.py`，MainWindow 通过
   `layout.addWidget(panel)` 接入，通过信号交互。
4. **新纯逻辑**（算法/规则/转换）→ 放入 `privacyguard/utils/` 或
   `privacyguard/ocr/` 下对应模块，编写独立单元测试。
5. **新 Mixin 方法组**（仅当功能与 MainWindow 状态深度耦合且无法用信号解耦时）
   → 放入 `privacyguard/ui/mixins/xxx_mixin.py`，在类 docstring 中
   写明接口契约（需要 MainWindow 提供哪些属性和方法）。

**主入口只接受必要的信号接线、菜单、工具栏、快捷键和独立模块调用。** 超过 50 行的非布局实现应拆到职责模块。不要把逻辑堆到已有超长函数中。

运行 `python scripts/check_architecture.py --tracked`。检查入口新增定义、模块反向依赖、文件与函数增长、根目录和敏感文件类别。阈值、例外和复查范围统一见[协作规程 §2](docs/AI_COLLABORATION.md)。脚本适用于 Python 3.11，无需启动 GUI。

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

所有新模块都在 [目录索引](docs/current/PROJECT_STRUCTURE.md) 和 [架构说明](ARCHITECTURE.md) 登记。开发工具与 CI 不进入运行包。按职责选择位置，见[存放表](docs/AI_COLLABORATION.md)。

## Common Commands

在项目根目录使用 Windows `.\venv_win\Scripts\python.exe` 或 macOS `./venv_macos_release/bin/python3`。以下 `python` 指相应环境的解释器。

```text
python main.py
python scripts/check_architecture.py --tracked
python scripts/license_headers.py check
python -m ruff check main.py privacyguard tests
python -m compileall -q main.py theme.py privacyguard tests
python -m unittest discover -s tests/unit -t . -p "test_*.py"
python main.py --self-test
```

- Windows 可使用 `powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1`，macOS 可用 `bash scripts/run_regression.sh`。无 Git 的源码包使用无参数结构检查。脚本内含的集成测试不重复计数。
- 当前测试证据及跳过原因见[本机复查](docs/current/RECHECK_AUDIT_20261230.md)与 DEV_LOG。真实材料不进仓库，合成样本覆盖同样行为。额外复测 Windows 英文终端、CRLF、旧配置和干净检出。CI 无法代替本地恢复路径，本机结果也不代表其他系统。
- 需要回退时读 [回退指引](ROLLBACK_GUIDE.md)。正式版本与本地测试包分开。v40.2.3 Windows 包仍不得分发。

## Packaging

Docs: `docs/packaging/README.md`, `docs/packaging/windows-packaging-guide.md`,
`docs/packaging/macos-packaging-guide.md`, `packaging/README.md`.

```bash
# macOS
bash packaging/macos/scripts/build_portable.sh

# Windows
packaging/windows/scripts/build_complete.bat
```

---

## Current Development Direction

工作范围以本次授权和交接为准。按职责接入新功能。旧重构记录见 `docs/current/MAIN_PY_REFACTOR_PLAN.md`。批量规则、模板等列在后续候选中，不自动实施。评估清单项目先在 `docs/current/IMPROVEMENT_PLAN_20261212.md` §7 写下结论，再按协作规程开任务分支。
