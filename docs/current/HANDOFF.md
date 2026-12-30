# 交接现场

## 2026-12-30 · Windows 清风蓝本地试用 · 未发布

- 先执行 `git status -sb`、`git log -1 --oneline`，读取 `version.txt`。本轮 `codex/blue-ui-406` 来自 `codex/mint-home-406` 的 `dd348ff`。未推送、未合入、未改版本号。正式 v40.4.6 及历史回退点保留。
- 本轮 Windows 包由 `c900bbe` 构建，位于 `releases/candidates/blue-ui-preview/`。仅本地试用。两份延伸到页外的水印样本，提取或截去前需要先在副本核对并处理水印。保留安全拦截。
- 先看[清风蓝复验](BLUE_UI_AUDIT_20261230.md)和[统一设计规范](../UI_DESIGN.md)。提取、截去固定在 PDF 顶栏。提取原文不带工作台遮罩与密码。新增界面复用共享样式和按钮状态。严禁放宽安全导出校验。
- 先读[复查记录](RECHECK_AUDIT_20261230.md)和[上一轮七阶段](SAFETY_SLIM_AUDIT_20261230.md)。暂停使用先前 `569991e` 的 Safety-Slim-Test 处理敏感材料，已发现资源残留和误删问题。旧版仅供对照，未覆盖。
- 此前已补齐继承原图、实心小图块下隐藏文字、跨行待涂黑、无框和斜表格状态保护。原件只读，试用包不得替换正式附件。对已发出的文件不能追溯修复。
- 新功能、修复、重构共用 [AGENTS](../../AGENTS.md) 和[协作规程](../AI_COLLABORATION.md)。提交前按实际范围测试，执行 `python scripts/check_architecture.py --tracked`，确认显式暂存清单。结构例外变更单列复核。
- 回退使用 `dd348ff` 源码或独立解压 [Mint-Home-Test](MINT_HOME_AUDIT_20261230.md)。双码保留原图，变更前核实来源和目标。未做 macOS 原生复测。按[回退指南](../../ROLLBACK_GUIDE.md)使用独立工作树。

- 专题参照[平铺与页外副本](RELEASE_AUDIT_20261229_V4046.md)、[印章与签字](RELEASE_AUDIT_20261229_V4045.md)、[抗水印](RELEASE_AUDIT_20261228_V4044.md)及[初次整改](REMEDIATION_RESULTS_20261226.md)。
