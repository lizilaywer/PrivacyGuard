# 交接现场

## 2026-12-30 · Windows 安全整改本地试用 · 7/7

- 本机试用 ZIP 以 `569991e` 的构建为准。目录 `releases/candidates/safety-slim-preview/`，含校验文件、独立虚构样张与说明。已核对两轮构建、中文路径、旧包与回退清单。请保留正式 v40.4.6，不要用试用 ZIP 替换正式附件。

- 七阶段程序在 `4aee6df`，另补测试 PDF 的归档规则。回退使用本地逐文件核对过的 `-exact.zip`。历史提交导出源码请用 `git -c core.autocrlf=false archive`。

- 当前在 `codex/safety-slim-406`，起点 `e7a1ed4`。正式 v40.4.6 和上次试用包保留，未推送。工作区以 `git status -sb` 和 `git log -1` 为准。
- 完成可恢复归档，复核旋转、表格和便携包输入。Windows `venv_win` 全量 1403，3 跳过（as of v40.4.6）。试用反馈须说明导出方式。工作台草稿、保留版式附加信息以及待确认位置仍需核对。
- 先看[安全整改复验](SAFETY_SLIM_AUDIT_20261230.md)，本机脚本、真实卷宗、导出和备份不入库。未做 macOS 原生复测。

## 2026-12-29 · Windows 按排版识别水印的本地试用

- 请使用含分隔线修复的最终试用构建。中间提交 `50cfc0b` 在彩色版面和多条分隔线下漏检，不可交付。Windows 全量 1,347 项，3 跳过。
- 当前本地分支 `codex/watermark-layout` 基于上一试用 `c956c34`，试用目录 `releases/candidates/watermark-layout-preview/`。正式版仍为 v40.4.6，未推送，未做 macOS 原生验证。回退可用独立目录的上一试用包或正式包打开原件。
- 先看[排版水印复验](WATERMARK_LAYOUT_20261229.md)。新增识别通过绘制顺序和位置重复判断。禁止仅凭斜度或文字删除。继续使用原始操作数、字形、图形、页外副本及保存后重开校验。真实文件和本机测试目录不入库。

## 2026-12-29 · Windows 多格式水印本地试用

- 试用请使用包含页边偏移和重印核对的完整分支，勿交付中间构建 `2b52141`。本机全量 1,333 项，3 跳过。Windows 候选目录 `releases/candidates/watermark-patterns-preview/`。未做 macOS 原生验证。
- `codex/watermark-patterns` 源自正式版 `v40.4.6` 的 `f4dbbdb`。版本号不变。保留正式包和本地源码备份，未推送。回退用单独目录的正式包打开原件。v40.4.6 对带括号的姓名证号可能完全不提示。
- 先看 [复验记录](WATERMARK_PATTERNS_20261229.md)。不把兼容文字或号码前后缀当成批准删除的依据。保持首屏后限量抽查，手动入口与确认后全文检查都走同一份证据。不要随仓库分发测试包、真实样本或本机副本。

## 2026-12-29 · v40.4.6 平铺水印与导出

- `codex/release-40-4-6` 从试用 `47978f2` 继续，正式基线 `bd7b18b`。以 [v40.4.6 标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.6)、两个 ZIP 和两份 SHA-256 为准。远端 main 只快进，本机旧 main 保持独立。
- [复验和限制](RELEASE_AUDIT_20261229_V4046.md)包含速度、样本和页外文字保护。不要分发试用包。正文同名字段须另行脱敏，图片内水印不擦除。回退用 [v40.4.5](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.5) 独立解压，保留原件。
- 依据[检查表](RELEASE_CHECKLIST.md)核对两端原生构建、附件和[网站更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-6)。私人卷宗、导出、备份、日志和本地配置留在仓库外。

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

历史交接参见 [v40.4.5 存档](https://github.com/lizilaywer/PrivacyGuard/blob/v40.4.5/docs/current/HANDOFF.md)。勿合入独立本机 main，勿分发 v40.2.3 Windows。
