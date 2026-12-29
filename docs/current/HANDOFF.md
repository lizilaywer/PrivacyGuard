# 交接现场

## 2026-12-29 · Windows 平铺水印试用

分支 `codex/watermark-tile-safety`，程序 `4a557ee`，基于正式 v40.4.5 的 `bd7b18b`。详见[平铺水印复验](WATERMARK_TILES_20261229.md)。试用目录 `releases/candidates/watermark-tile-preview/`，备份 `backups/wm_405_trial/`。只在本地试用，禁止替换正式附件。原件、测试数据、日志和包不入库。正式发布另行验证两端。

## 2026-12-29 · v40.4.5 签字、印章和导出

- 发布分支 `codex/release-40-4-5` 从试用 `ab626ce` 继续。以 [v40.4.5 标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.5) 对应源码、两个 ZIP 和两个校验文件为准。远端 main 仅快进，本机旧 main 保持独立。勿分发 Ink-Test。
- 先读[复验记录](RELEASE_AUDIT_20261229_V4045.md)。图形与相交文字独立复核。签字栏笔迹和淡章建议须对照原图确认。倾斜图片和不易拆分的绘图仅重建受影响页。旧版遮罩可能留下底层矢量笔画，敏感件从原件重新核对。
- 双端 [CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml) 和[官网](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-5)按[检查表](RELEASE_CHECKLIST.md)复查。回退包为 [v40.4.4](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.4)，独立解压。以下为历史记录。

## 2026-12-29 · 印章与手写 Windows 本地试用

- 分支 `codex/ink-safety` 基于正式 v40.4.4 的 `e057eae`。依次为矢量处理 `e84d71f`、原图复核 `27378ef`、保护签字栏标点 `5d4907d`。请用完整分支，勿拼接中间版本。没有推送或发布。
- 先读[试用复验](INK_SAFETY_20261229.md)。Windows 本机与隔离副本各 1,296 项，3 跳过。原生程序及解压后各 22 项自检通过。试用 ZIP 和虚构样张在本机 `releases/candidates/ink-safety-preview/`，不入库。
- 淡章与签字待确认项看原图后才生效。模糊笔迹、灰黑手印及红圈仍需手工核对。有复杂交叉图形的页可能转为图片。正式发布前另核对锁定依赖和双端运行。回退用独立的 v40.4.4 从原件开始，旧版矢量章和签字优先纯图输出。

## 2026-12-28 · v40.4.4 抗水印识别

- 发布分支 `codex/release-40-4-4` 源自 v40.4.3 的 `79bba30` 与本地试用 `3f6e30c`。以 [v40.4.4 标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.4)对应提交及四个附件为准。远端 main 仅快进，本机旧 main 保持独立。
- 先读[本轮复验](RELEASE_AUDIT_20261228_V4044.md)。仅在识别时补读。排除后恢复也要核对原图，不能跳过待确认。已确认的手工标记与新一轮待确认范围分开。横放加印、孤字行、遮实的笔画仍需人工检查。
- 两端原生构建和解压自检见[同提交 CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml)。发布后核对[官网](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-4)。回退请独立解压 [v40.4.3](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.3)，从原件开始。真实材料和试用压缩包不入库。以下为历史交接。

## 2026-12-28 · P0 抗水印识别测试分支

- 当前为 `codex/watermark-ocr-p0`，基于 `79bba30`。只交付独立的 Windows 试用 ZIP。未推送、未改标签、未替换正式附件。回退用原版 v40.4.3。先读[试用记录](OCR_WATERMARK_P0_20261228.md)。
- 仅 OCR 期间补读，不清理底图。用户确认前不得把补读位置混入遮罩、导出、人名回填或全文覆盖统计。保留第 21 项桌面自检。真实样本、私有脚本及导出均不入库。

## 2026-12-28 · v40.4.3 发布交接

- 源自 v40.4.2 的 `442523d` 和水印试用 `870169e`，发布线 `codex/release-40-4-3`。以 [v40.4.3 正式标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.3) 对应提交、两个 ZIP 及校验文件为准。远端 main 走快进，勿把独立的本机旧 main 合入。
- 阅读[本次验证与边界](RELEASE_AUDIT_20261228_V4043.md)。自动提示只抽查，确认才处理全文。过密内容、扫描底图、正文与水印无法分离等情况需要人工检查。工作副本可撤销，导出前重新检查正文、印章和原遮罩。
- Windows 验收见[开发记录](DEV_LOG.md)。两端原生包、解压自检与签名以同一提交的 [CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml) 为准。按[清单](RELEASE_CHECKLIST.md)核对四项附件，发布后同步官网。仅用虚构展示素材，用户原件及本地配置留在库外。
- 回退用 [v40.4.2](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.2) 独立解压，从原件开始。旧版只支持手动去水印。以下为历史记录。

## 2026-12-28 · 水印提示本地试用

- 本地 `codex/watermark-open-check` 基于正式版 `442523d`。以该分支最新提交为准。版本仍是 v40.4.2，未推送、未合并、未发布。不要把独立的本机旧 `main` 合进来。
- 先读[水印排查与复验](WATERMARK_AUDIT_20261228.md)和[开发日志首条](DEV_LOG.md)。入口在 `watermark_review.schedule`，用户同意后才经 `PageEdit` 修改副本。水印提示和草稿、跨行、方向复核不可互相抢占。不要把阴性抽查当成全文安全结论。
- Windows 开发目录和干净副本复验通过，原生程序及 ZIP 解压后分别自检通过。新增两端便携自检 `watermark_prompt_undo_and_export`，macOS 实机未复验。手册截图是虚构样本。原件、临时文件、ZIP 和校验文件不提交。
- 独立试用目录为 `releases/candidates/watermark-preview/`。回退用 [v40.4.2 正式包](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.2) 和原件。发布时按[检查表](RELEASE_CHECKLIST.md)重新走双端验证。

## v40.4.2 发布交接留档

- 2026-12-27 · v40.4.2 发布线 `codex/release-40-4-2`，本地从 `491dd20` 继续。公开提交以 v40.4.1 为基线，合并定位和方向两次本机试用增量。交付以 [GitHub 正式标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.2) 对应提交和同批附件为准。不要把独立的本机旧 `main` 合回这条线。
- 先读[本轮验证](RELEASE_AUDIT_20261227_V4042.md)。方向预览显示原文，跨行橙框确认后才遮。方向只影响阅读和遮罩坐标，用户选择转正才修改工作副本。检查成品须重开并对照原图笔画、相邻字和替换次数。有隐藏文字的复杂源文件仍受导出保护。
- 程序入口、固定依赖与模型不变。真实样本、测试输出、配置和备份不进仓库。旧 Windows 试用包仅作差异比较。官网 `lizilaywer/privacyguard-site` 的首页、下载页、更新记录按 [发布检查表](RELEASE_CHECKLIST.md) 同步。
- 发布核验查看 [CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml) 与正式页的两个 ZIP、两个同名校验文件。需回退时单独解压 [v40.4.1](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.1)，保留原件并重新核对横向、倒置及密排行。

## v40.4.1 发布交接留档

- 2026-12-27 · v40.4.1 发布线。任务分支 `codex/dense-scan-wrap` 从远端 `main` 的 v40.4.0 继续。请以 [GitHub 标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.1) 和 [CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml) 核对实际发布状态。本机独立的 `main` 仍有旧历史，不要合回发布线。
- 本轮包括密排扫描页补查、预览确认、短行与既有跨行命中保护、导出后复核状态恢复和 Windows ZIP 过滤。入口与边界见 [STATUS](STATUS.md)、[DEV_LOG](DEV_LOG.md)。无需拼接测试版文件。测试样本、用户配置及产物不入库。
- 两端下载及校验在同一发布页，回退用 [v40.4.0](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0)。Windows 为 x64，Mac 为 macOS 14+ 苹果芯片临时签名版，未验证 Intel Mac。官网独立仓库 `lizilaywer/privacyguard-site`，发布后核对首页、下载与更新记录。旧网盘不沿用新版摘要。
- 后续发布按 [发布检查表](RELEASE_CHECKLIST.md) 操作。保留下方上一版交接，旧数字只属于对应标签。

旧版留档含 v40.4.0 的[完整交接](https://github.com/lizilaywer/PrivacyGuard/blob/v40.4.4/docs/current/HANDOFF.md)和[整改记录](REMEDIATION_RESULTS_20261226.md)。勿合并本机独立 main，勿分发 v40.2.3 Windows。
