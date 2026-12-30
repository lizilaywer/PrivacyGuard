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
