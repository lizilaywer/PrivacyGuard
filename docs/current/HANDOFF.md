# 交接现场

## 2026-12-30 · 同版本经典外观

v40.4.7-classic 由 v40.4.7 清风蓝候选版派生，仅调整首页、工作台标题、工具排列、底栏与配色。识别、提取、截去、文件保护和构建检查沿用同一份代码。下载名称含 Classic，并为改名后的 ZIP 单列对应的校验文件。历史白色首页源码快照 pre-ui-40.4.7 供回看，缺少后续行为修复。

## 2026-12-30 · v40.4.7 双平台发布线

从 17f54f4 升级。Windows 与 Apple Silicon 使用各自原生构建。经典外观保留相同处理逻辑，旧界面快照 4635c79 仅作历史对照，正式回退 v40.4.6。每次发布先查远端和 CI。 见[双平台复验](RELEASE_AUDIT_20261230_V4047.md)。

## 2026-12-30 · 清风蓝 A 桌面试用 · 本地

- 当前分支 codex/sky-desktop-406，源自 c636a09。先核对分支、状态与 version.txt，再读[桌面复验](SKY_DESKTOP_AUDIT_20261230.md)与[设计规范](../UI_DESIGN.md)。未改版本，未推送或发布。
- 本次 Windows 试用包由 a94ce87 构建，核对摘要后独立解压。保留 c636a09 源码备份与 c900bbe 试用包。新包与对照位于 releases/candidates/sky-desktop-preview/。提取时顶部主按钮导出原文，「更多」另有主文档导出。不可合并两个授权流程。
- macOS 只做分支和打包入口检查，仍待真机。正式附件沿用 v40.4.6。

## 2026-12-30 · Windows 清风蓝本地试用 · 未发布

- 先执行 `git status -sb`、`git log -1 --oneline`，读取 `version.txt`。本轮 `codex/blue-ui-406` 来自 `codex/mint-home-406` 的 `dd348ff`。未推送、未合入、未改版本号。正式 v40.4.6 及历史回退点保留。
- 本轮 Windows 包由 `c900bbe` 构建，位于 `releases/candidates/blue-ui-preview/`。仅本地试用。两份延伸到页外的水印样本，提取或截去前需要先在副本核对并处理水印。保留安全拦截。
- 先看[清风蓝复验](BLUE_UI_AUDIT_20261230.md)和[统一设计规范](../UI_DESIGN.md)。提取、截去固定在 PDF 顶栏。提取原文不带工作台遮罩与密码。新增界面复用共享样式和按钮状态。严禁放宽安全导出校验。
- 先读[复查记录](RECHECK_AUDIT_20261230.md)和[上一轮七阶段](SAFETY_SLIM_AUDIT_20261230.md)。暂停使用先前 `569991e` 的 Safety-Slim-Test 处理敏感材料，已发现资源残留和误删问题。旧版仅供对照，未覆盖。
- 此前已补齐继承原图、实心小图块下隐藏文字、跨行待涂黑、无框和斜表格状态保护。原件只读，试用包不得替换正式附件。对已发出的文件不能追溯修复。
- 新功能、修复、重构共用 [AGENTS](../../AGENTS.md) 和[协作规程](../AI_COLLABORATION.md)。提交前按实际范围测试，执行 `python scripts/check_architecture.py --tracked`，确认显式暂存清单。结构例外变更单列复核。
- 回退使用 `dd348ff` 源码或独立解压 [Mint-Home-Test](MINT_HOME_AUDIT_20261230.md)。双码保留原图，变更前核实来源和目标。未做 macOS 原生复测。按[回退指南](../../ROLLBACK_GUIDE.md)使用独立工作树。

- 专题参照[平铺与页外副本](RELEASE_AUDIT_20261229_V4046.md)、[印章与签字](RELEASE_AUDIT_20261229_V4045.md)、[抗水印](RELEASE_AUDIT_20261228_V4044.md)及[初次整改](REMEDIATION_RESULTS_20261226.md)。
