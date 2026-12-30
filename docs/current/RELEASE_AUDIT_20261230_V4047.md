# v40.4.7 · 清风蓝与经典外观的验收范围

[下载与校验](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7) · [经典外观](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7-classic) · [用法](../../user-guides/用户使用手册.md#desktop407) · [上一正式版](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.6)

## 版本与回退

- 改版前的完整源码为 4635c79，标签 pre-ui-40.4.7，包含前期安全复查。原始快照不含后续对提取、截去、设置和批量任务的交互修复。喜欢早期设计的用户请选择同步这些修复的经典外观版。
- 两个外观同属 40.4.7，独立解压，分别核对相应 ZIP 的 SHA-256。先保存工作、退出再切换。两者可能共用用户配置和草稿。保留之前的安装目录和原件，不跨目录混用二进制文件。
- [前期安全复查](RECHECK_AUDIT_20261230.md)覆盖已有实心遮挡、隐藏 OCR 和原图残留、跨行待确认项、表格斜线和水印。[七阶段本地试用](SKY_DESKTOP_AUDIT_20261230.md)记录视觉、文档和资源对照。此前试用包的摘要不用于正式包。

## 发布验收方法

1. Windows x64 和 macOS Apple Silicon 分别执行全量回归和离线自检。CI 的原生窗口脚本使用虚构文档，选择 windows 或 cocoa 后端，以 1、1.25、1.5、2 倍 Qt 缩放启动独立进程，记录实际 DPR。检查 800 × 600 与 1440 × 900 客户区的首页、PDF 及提取和截去。窗口截图仅取程序区域。
2. 在画布拖出遮罩，检查目标与邻字、提取区上下界，先取消再确认原文导出，重开检查文字范围。截去时先取消，再确认后核对页高、第二页、下方遮罩位移，撤销后重新比较坐标和原件。
3. Windows 核对运行库、模型、压缩包和解压后的程序。macOS 核对 arm64 原生包、临时签名、解压运行及独立 LibreOffice 重开。两端检查跨行、旋转、签字与绘图、去水印、遮罩原文移除和导出。最终记录以各标签的 [CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml) 与发布页为准。
4. 仅展示虚构材料。真实样本限本地临时副本，禁止将案卷、配置、草稿、真实识别记录或临时测试目录上传。

Qt 缩放测试不涵盖所有物理显示器、触控板及混合 DPI 跨屏切换。macOS 要求 Apple Silicon 和 macOS 14 以上，未做 Apple 公证。Windows 需要 x64。未验证 Intel Mac。不能从测试材料推算其他文件的识别准确率。提取保留原文，出件前逐页复核。

## 2026-12-31 · 原生运行结果

| 构建 | Windows x64 | macOS arm64 |
| --- | --- | --- |
| [清风蓝 6006edf](https://github.com/lizilaywer/PrivacyGuard/actions/runs/52784296899) | 1,461 通过，3 跳过 | 1,462 通过，2 跳过 |
| [经典外观 6ddd1fc](https://github.com/lizilaywer/PrivacyGuard/actions/runs/52784843242) | 1,461 通过，3 跳过 | 1,462 通过，2 跳过 |

- 每种外观在两端的回归和打包阶段均运行 1,464 项。两份指定公章、手印样本不入库，Windows 另跳过符号链接权限测试。导航与截去 43 项另做独立复跑，不累加统计。清风蓝[复跑](https://github.com/lizilaywer/PrivacyGuard/actions/runs/52786090197)也通过，两个 macOS 任务的 36 张窗口截图逐一相同。GitHub 的窗口截图仅短期保留。
- 两套界面各在 Windows 和 macOS 取得 4 档 × 9 个场景的原生截图，共 144 张。Windows 工作站另测 100% 至 300% 共 7 档。未在实体 Mac 上人工操作触控板或跨屏拖动。
- 对 5 份本地 PDF 的临时副本分别验证两版提取、删中间页、报告、截去和重开。两份先按原流程在工作副本处理页外水印。各版 21 个输出页、两种渲染比例的 42 个摘要与改版前相同，原件字节不变。另在两份副本叠加黑框、跨行区域、批注和链接，以三种方式导出 6 份文件，检查了底层文字、旧链接、遮罩中心和非目标区域。
- 两版共用文档核心。用 20 类合成扫描质量、四种朝向和四套 OCR 选项复测这份核心，涵盖歪斜、灰度噪声、短行、密排、模糊、低分辨率、传真和压缩。320 组均识别到测试指定的单行与跨行组。三种模式共重开 960 份成品，测试定义内的目标笔画未漏遮、邻字未损伤，逐项统计与历史对照相同。此项是样本回归，不能外推到所有文档。
- 原生包的检查含离线 OCR、重开、撤销、加密、原稿保护和导出。Windows 在本机另行解压到中文路径启动。macOS 独立使用 LibreOffice 重开带嵌套表格、页眉页脚及脚注的 Word，检查页数、原件与测试标记。两版来自同一条开发线，运行代码差异限于 `theme.py`、`toolbar_actions.py`、`document_bar.py`、`workspace_header.py` 和 `home_page.py`。

### 发布文件

每份压缩包以同目录的 `.sha256` 文件为准。经典版外层增加 Classic 文件名标识，包的字节与对应构建产物相同。均与 v40.4.6 对照了 6 个模型、许可、私有文档与配置排除项。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| PrivacyGuard-v40.4.7-Windows-Portable.zip | 318,566,334 | `61b38f2b8aa1145254e851e1029d75539cd60919a22e3c66896f185e5acdd939` |
| PrivacyGuard-40.4.7-macOS-arm64-portable.zip | 317,469,032 | `e861f9c93dd6e0af5d750290285f563e510bff6027c814419075b2156efb03e8` |
| PrivacyGuard-v40.4.7-Classic-Windows-Portable.zip | 318,565,677 | `459a77ce9473f9bf031590dbc78fd0008173a89c9a42f765d4f1e37e9d0bd8e5` |
| PrivacyGuard-40.4.7-Classic-macOS-arm64-portable.zip | 317,467,635 | `8adf493eaf8aa34b6c21584af05e65564007fe4669e57151c90f88dca7cfa8f7` |
