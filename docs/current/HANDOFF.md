# 交接现场

## 2026-12-30 · Windows 本地安全复查 · 未发布

- 先执行 `git status -sb`、`git log -1 --oneline`、读取 `version.txt`。本轮 `codex/recheck-guidelines-406` 从 `62b7e9f` 开始。未推送、未合入、未改版本号。正式 v40.4.6 及历史回退点保留。
- 先读[复查记录](RECHECK_AUDIT_20261230.md)和[上一轮七阶段](SAFETY_SLIM_AUDIT_20261230.md)。暂停使用先前 `569991e` 的 Safety-Slim-Test 处理敏感材料，已发现资源残留和误删问题。旧版仅供对照，未覆盖。
- 本轮补齐继承原图、实心小图块下隐藏文字、跨行待涂黑、无框和斜表格状态保护。原件只读，试用包不得替换正式附件。对已发出的文件不能追溯修复。
- 新功能、修复、重构共用 [AGENTS](../../AGENTS.md) 和[协作规程](../AI_COLLABORATION.md)。提交前按实际范围测试，执行 `python scripts/check_architecture.py --tracked`，确认显式暂存清单。结构例外变更单列复核。
- 首页仅做仓库外视觉方案。待用户选定再实现，不改变现有入口、二维码和署名。真实案卷、配置、导出、原始日志和备份不入库。
- Windows 仅试用本次 `c3835cf` 构建的 `Safety-Recheck-Test`，路径 `releases/candidates/safety-recheck-preview/`。详见复查记录。未做 macOS 原生复测，未进行正式发布。按[回退指南](../../ROLLBACK_GUIDE.md) 使用独立工作树，严禁覆盖未知工作。
- 专题参照[平铺与页外副本](RELEASE_AUDIT_20261229_V4046.md)、[印章与签字](RELEASE_AUDIT_20261229_V4045.md)、[抗水印](RELEASE_AUDIT_20261228_V4044.md)及[初次整改](REMEDIATION_RESULTS_20261226.md)。
