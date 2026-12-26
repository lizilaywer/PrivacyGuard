# 交接现场

- 2026-12-26，Windows 11 x64。分支 `codex/redaction-integrity`，源码候选 v40.4.0。首轮构建提交 `1d4d267`，随后补充 Word 首次载入和 Windows 解压自检，精确 HEAD 用 `git rev-parse HEAD` 核对。
- 起点 `codex/github-publication` 的 `867f43a`，比 `origin/main` 的 `ee88bf2` 多一次协作规程提交。本机 `main` 历史独立，切勿互合并。保留既有 v40.3.7 两个发布，不发标签或覆盖下载。
- 工作树交接范围仅为已提交的代码、工具、测试、文档和一张虚构样本截图。个人配置、临时脚本、样本、日志、构建目录和便携成品均不入库。不要按提交号拼装源文件，取完整候选树。
- 先读[本轮实测](REMEDIATION_RESULTS_20261226.md)、[最新状态](STATUS.md)和[开发日志首条](DEV_LOG.md)。缺陷原貌在[独立审查](INDEPENDENT_AUDIT_20261226.md)，部分内容仅适用于旧版。
- 主体变更
  - 文档代次、页终态、图像转正、配置保护、草稿和结构编辑事务。切换前验证，拒绝错页回写。
  - 跨行姓名和完整关键词走原复核栏，同源相邻行分段显示，确认两框、一次替换。未确认仍未遮。重叠取保护并集。
  - PDF 裁边与邻字检查，内容疑点可返回或继续。Word 预览绑定 XML 段落、同段软换行和图片提示，批量分状态。
  - 继续使用 RapidOCR 3.9.2 与既有 ONNX 模型。局部字形定位不需要独立显卡。字符候选仍默认关闭。
  - 工作台 PDF 访问统一调度。高分屏按预算渲染，放大后支持滚到页面最右端。
- 本地使用 `venv_win/Scripts/python.exe` 和独立按清单重建的 Python 3.11.9，隔离用户目录与工作副本。两套各 1,020 项，1,017 通过、3 跳过。另跑 29 个界面用例和 17 项程序自检。最后一轮 22 组离屏与 4 组 Windows 原生界面脚本通过。
- 重点复查过 360 页断行成品、28 份页面变换、33 份三种 PDF 策略对照、Word 表格与混排、公开目录整词替换、240 处扫描目标和 504 处复杂扫描目标。复验仍有 12 行遮罩触及旁字的深色边缘，不能宣称扫描件零误伤。
- 首轮 Windows 包在离屏冷启动时曾超过预览自检的 6 秒总时限。后续五组对照通过。分开检查页面首次加载和 40 × 30 图片完整解码，Windows 打包在发布 ZIP 前用隔离目录再次启动。macOS 打包改用与源码测试相同的原生运行环境，维持最低系统要求检查。
- 本地已验证 Windows 构建资料包解压后可生成便携包。最终候选以实际提交对应的 [CI 记录](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml?query=branch%3Acodex%2Fredaction-integrity) 和同批 ZIP 摘要为准。以 `verify-portable:` 开头的推送会触发两端原生构建，不自动发布。
- 未做 Windows 10、Intel Mac、全版本 macOS、Microsoft Word 桌面版和全部真实案卷覆盖。Mac 目标仍为 Apple Silicon、macOS 14 以上、临时签名，未公证。历史 v40.2.3 Windows 包禁发。
- 下一轮如需正式发布，先核对目标提交的两端构建、解压自检、署名文件、资源摘要和隐私清单，按 [发布检查表](RELEASE_CHECKLIST.md) 操作。
