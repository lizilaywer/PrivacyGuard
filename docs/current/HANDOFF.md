# 交接现场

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

## v40.4.0 发布交接留档

- 2026-12-26。v40.4.0 正式发布线，基于 `codex/redaction-integrity` 的 `d3637b8` 和正式版文档。核对 [发布标签](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0) 与远端 `main`，不要把本机独立的 `main` 合进来。旧版 v40.3.7、v40.3.7-windows 保留回退，不发 v40.2.3 Windows。
- 应用源码不变。两端通过[上一轮原生构建](https://github.com/lizilaywer/PrivacyGuard/actions/runs/51948204740)，本轮从正式说明所在提交重新打包。校验以正式版附件为准。官网在独立仓库 `lizilaywer/privacyguard-site`，发布后按检查表触发同步。
- 工作树交接范围仅为已提交的代码、工具、测试、文档和一张虚构样本截图。个人配置、临时脚本、样本、日志、构建目录和便携成品均不入库。不要按提交号拼装源文件，取完整候选树。
- 先读[本轮实测](REMEDIATION_RESULTS_20261226.md)、[最新状态](STATUS.md)和[开发日志首条](DEV_LOG.md)。缺陷原貌在[独立审查](INDEPENDENT_AUDIT_20261226.md)，部分内容仅适用于旧版。
- 主体变更
  - 文档代次、页终态、图像转正、配置保护、草稿和结构编辑事务。切换前验证，拒绝错页回写。
  - 跨行姓名和完整关键词走原复核栏，同源相邻行分段显示，确认两框、一次替换。未确认仍未遮。重叠取保护并集。
  - PDF 裁边与邻字检查，内容疑点可返回或继续。Word 预览绑定 XML 段落、同段软换行和图片提示，批量分状态。
  - 继续使用 RapidOCR 3.9.2 与既有 ONNX 模型。局部字形定位不需要独立显卡。字符候选仍默认关闭。
  - 工作台 PDF 访问统一调度。高分屏按预算渲染，放大后支持滚到页面最右端。
- 本地使用 `venv_win/Scripts/python.exe` 和独立按清单重建的 Python 3.11.9，隔离用户目录与工作副本。两套各 1,035 项，1,032 通过、3 跳过。另跑 31 个界面用例和 17 项程序自检。最后一轮 22 组离屏与 4 组 Windows 原生界面脚本通过。
- 重点复查过 360 页断行成品、28 份页面变换、33 份三种 PDF 策略对照、Word 表格与混排、公开目录整词替换、240 处扫描目标和 504 处复杂扫描目标。复验仍有 12 行遮罩触及旁字的深色边缘，不能宣称扫描件零误伤。
- 手工框选只在有明确主文字时滤掉外沿轻微擦入的邻字，不缩小手工框。用真实拖拽验证全文手选及自定义关键词两条路径。
- 单独延长等待未能解决 Windows 全新目录的 Word 预览问题。初次载入不再导航到空白页，Qt 事件和页面自报需匹配当前会话，尚未显示时遇到异常退出只重试一次。异常退出只在不完整的引擎副本中观察到，完整副本可复现空白页抢先完成。
- 首轮 macOS 源码通过，后续两次有任务因托管资源不足取消。当前工作流复用已跑过回归的原生主机，Windows 和 macOS 均需逐项核对解压成品自检。
- 本地已验证 Windows 构建资料包解压后可生成便携包。最终候选以实际提交对应的 [CI 记录](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml?query=branch%3Acodex%2Fredaction-integrity) 和同批 ZIP 摘要为准。以 `verify-portable:` 开头的推送会触发两端原生构建，不自动发布。
- 未做 Windows 10、Intel Mac、全版本 macOS、Microsoft Word 桌面版和全部真实案卷覆盖。Mac 目标仍为 Apple Silicon、macOS 14 以上、临时签名，未公证。历史 v40.2.3 Windows 包禁发。
- 新版本按 [发布检查表](RELEASE_CHECKLIST.md) 重新核对两端构建、校验文件和官网同步情况。
