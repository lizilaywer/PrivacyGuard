# 交接现场

## 2026-12-30 · Windows 薄荷绿首页本地试用 · 未发布

- 先执行 `git status -sb`、`git log -1 --oneline`、读取 `version.txt`。本轮 `codex/mint-home-406` 从 `4635c79` 开始。未推送、未合入、未改版本号。正式 v40.4.6 及历史回退点保留。
- 先读[复查记录](RECHECK_AUDIT_20261230.md)和[上一轮七阶段](SAFETY_SLIM_AUDIT_20261230.md)。暂停使用先前 `569991e` 的 Safety-Slim-Test 处理敏感材料，已发现资源残留和误删问题。旧版仅供对照，未覆盖。
- 此前已补齐继承原图、实心小图块下隐藏文字、跨行待涂黑、无框和斜表格状态保护。原件只读，试用包不得替换正式附件。对已发出的文件不能追溯修复。
- 新功能、修复、重构共用 [AGENTS](../../AGENTS.md) 和[协作规程](../AI_COLLABORATION.md)。提交前按实际范围测试，执行 `python scripts/check_architecture.py --tracked`，确认显式暂存清单。结构例外变更单列复核。
- 已按用户选择的第二版实施[薄荷绿首页](MINT_HOME_AUDIT_20261230.md)。双码可放大。保留原许可、分流、拖放和复核路径。换码时先核实来源和目标，再同步更新校验和尺寸测试。
- 本轮试用以 `50047a0` 构建的 `Mint-Home-Test` 为准，在 `releases/candidates/mint-home-preview/`。摘要、回归和已知限制见[本次记录](MINT_HOME_AUDIT_20261230.md)。
- 上轮 `c3835cf` 的 Safety-Recheck-Test 是回退包。源码回退点 `4635c79` 已归档核对。未做 macOS 原生复测。按[回退指南](../../ROLLBACK_GUIDE.md) 使用独立工作树。

- 专题参照[平铺与页外副本](RELEASE_AUDIT_20261229_V4046.md)、[印章与签字](RELEASE_AUDIT_20261229_V4045.md)、[抗水印](RELEASE_AUDIT_20261228_V4044.md)及[初次整改](REMEDIATION_RESULTS_20261226.md)。
