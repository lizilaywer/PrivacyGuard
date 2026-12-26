<div align="center">

![PrivacyGuard：先脱敏，再上传](assets/showcase/banner.svg)

# PrivacyGuard · 脱敏卫士

**先脱敏，再上传。让 PDF / Word 的隐私处理在本机完成。**

一个由中国基层律师从真实文书工作需求出发、借助 AI 持续开发的开源桌面工具。

[![CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/release-v40.4.0-167d89)](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![Desktop](https://img.shields.io/badge/desktop-Windows%20%7C%20macOS-526479)](#下载与运行)
[![Stars](https://img.shields.io/github/stars/lizilaywer/PrivacyGuard?style=social)](https://github.com/lizilaywer/PrivacyGuard/stargazers)

[官网](https://lizilaywer.github.io/privacyguard-site/) · [下载与运行](#下载与运行) · [更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html) · [功能一览](#功能一览) · [使用手册](user-guides/用户使用手册.md) · [English](README_EN.md) · [反馈问题](https://github.com/lizilaywer/PrivacyGuard/issues)

**[下载 Windows x64](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.0/PrivacyGuard-v40.4.0-Windows-Portable.zip)　·　[下载 macOS 苹果芯片版](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.0/PrivacyGuard-40.4.0-macOS-arm64-portable.zip)**

v40.4.0　·　[版本说明与校验文件](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0)　·　[新手指南](https://lizilaywer.github.io/privacyguard-site/download.html#first-run)

</div>

## 为什么做脱敏卫士

律师在整理卷宗、分享裁判文书、准备培训材料，或使用 AI 辅助工作时，经常需要先处理姓名、手机号、证件号和账户等信息。逐页查找费时，扫描件又不能直接搜索。

PrivacyGuard 把**智能扫描、手动补充、预览检查和导出**放进同一个本地工作台，帮助你在资料分享之前完成必要的隐私处理。核心文档处理不需要云端模型或 API Key；OCR 使用本地模型。安装依赖、下载软件以及主动打开反馈或在线手册仍需要网络。

它来自实际工作中的需要，也欢迎更多使用者带着匿名样本、问题和改进一起参与。

## 看看实际界面

### v40.4.0 · 姓名换行也能一起复核

这一页里，“顾予”在上一行最右侧，“宁”在下一行最左侧。在自定义关键词里填 `顾予宁|某甲`，运行智能脱敏，打开复核就能同时查看两段。在右侧点一次 **确认**，两处都遮住，替换词“某甲”只写一次。同一页的“顾予安”原样保留。

![Windows 实拍。虚构庭审笔录里同一个名字的两段同时定位，右侧可放大核对](assets/showcase/wrapped-review-v40.4.png)

**有疑问就对照原文。** 点“定位”看上下文，误配时点“排除此处”。PDF 跨行候选在确认前不会遮罩。跨页、分栏和表格要逐处核对。Word 支持同一段内的软换行，图片里的文字要另行处理。

[查看操作说明](user-guides/用户使用手册.md) · [查看测试范围与已知限制](docs/current/REMEDIATION_RESULTS_20261226.md)

### 常用流程与复核栏

常用操作仍是“打开 → 脱敏 → 复核 → 导出”。新增的侧栏平时收起，可定位、确认或只排除某一处，并支持撤销；小字/二维码补查只生成候选，确认后才加遮罩。

![v40.3 复核栏，使用虚构文档](assets/showcase/review-v40.3.png)

<details>
<summary>查看三种导出方式与规则模板</summary>

![PDF 导出方式与附加内容清点](assets/showcase/export-options-v40.3.png)

![规则模板与逐文件设置入口](assets/showcase/templates-v40.3.png)

导出时如发现作者等文档属性、裁边外内容、附件、链接或表单，软件会提示选择处理方式。模板可导入/导出，逐文件规则与精确词编号均为可选。详细例子见 [v40.3 快速说明](user-guides/v40.3安全升级快速说明.md)。

</details>

以下为 **v40.2.5 Windows 源码运行实拍**，文档由脚本生成，内容全部虚构。页面遮罩属于编辑预览，实际脱敏结果以导出并复核的文件为准。

### 一个入口，四种工作方式

![首页：PDF、Word、批量替换与图片合并入口](assets/showcase/home.png)

### PDF：扫描发现候选项，人工检查后导出

![PDF 智能脱敏工作台，虚构手机号码已标记](assets/showcase/pdf.png)

### Word：原文与替换结果并排检查

![Word 原文与替换后预览](assets/showcase/word.png)

[观看两分钟操作快闪（B站）](https://www.bilibili.com/video/BV1NPDYB4EP1)

## 功能一览

| 工作场景 | 已实现的能力 |
| --- | --- |
| 跨行复核 | 同栏相邻行按完整词定位，确认两段只需一次操作。支持完整关键词、手机号和启用后的称谓人名，图片受 OCR 质量限制 |
| PDF 智能扫描 | 文字层搜索、扫描页 OCR、混合页文字层与图像块处理；证件、手机、邮箱、银行卡等内置规则，部分规则含校验位复核 |
| 手动精确处理 | 框选遮罩、黑白及自定义颜色、关键词全文定向遮罩、撤销与重做 |
| 法律文书辅助 | 称谓锚定的人名与部分机构名规则、名称跨页传播；印章和签名手印候选检测，需人工复核 |
| PDF 页面编排 | 多页网格、旋转、插页、删页、纵向区域提取与截去、书签浏览与编辑 |
| PDF 导出 | 对选中区域执行内容移除及图像像素处理；可选 AES-256 打开/编辑密码、脱敏统计报告 |
| Word 替换 | 正文、嵌套表格、页眉页脚、超链接与软换行。支持精确词、正则规则、手动标记和双栏预览 |
| Word 批处理 | 共用规则或逐文件指定规则。区分未设规则、零命中、图片待核对、跳过和失败 |
| 配套工具 | 图片排序合并 PDF、全文搜索、会话草稿恢复、临时文件及痕迹清理 |

> 称谓人名规则默认关闭，按需启用；规则识别和 OCR 都可能误判或漏判。全文搜索对混合页图像内容的覆盖与智能脱敏管线不同，不能把“搜索不到”当作“没有敏感信息”。

## 下载与运行

### 直接使用

**[v40.4.0 正式版](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0)**　请下载对应平台的 ZIP 并完整解压，无需另装 Python。打开前可对照同名的 SHA-256 文件核验。

| 平台 | 便携包 | 校验文件 | 如何运行 |
|---|---|---|---|
| Windows 10 / 11，64 位 | [下载 Windows ZIP](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.0/PrivacyGuard-v40.4.0-Windows-Portable.zip) | [SHA-256](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.0/PrivacyGuard-v40.4.0-Windows-Portable.zip.sha256) | 运行 `PrivacyGuard\PrivacyGuard.exe`，程序未签名 |
| macOS 14 及以上，Apple Silicon | [下载 macOS ZIP](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.0/PrivacyGuard-40.4.0-macOS-arm64-portable.zip) | [SHA-256](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.0/PrivacyGuard-40.4.0-macOS-arm64-portable.zip.sha256) | 打开 `PrivacyGuard.app`，临时签名，未公证，不支持 Intel Mac |

首次使用请看[官网下载页](https://lizilaywer.github.io/privacyguard-site/download.html)和[跨行复核示例](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-0)。升级时建议保留原文件夹，新版解压到新目录。

- **回退到 v40.3.7**　[Windows](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.3.7-windows) · [macOS](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.3.7)。旧版没有 v40.4.0 的跨行复核和导出修复。请先保留原件并完成当前复核。
- 历史 **v40.2.3 Windows 包不可分发**，请勿使用或转发。验收范围见 [当前状态](docs/current/STATUS.md)。
- v40.3.0 源码、便携候选包与平台验证状态见 [升级验收记录](docs/current/UPGRADE_COMPLETION_20261119.md)；只有通过原生验证的包才可分发，BuildKit 是源码资料包。

### 从源码运行（Python 3.11，64 位）

```powershell
# Windows / PowerShell
git clone https://github.com/lizilaywer/PrivacyGuard.git
cd PrivacyGuard
py -3.11 -m venv venv_win
.\venv_win\Scripts\python.exe -m pip install -r requirements.txt
.\venv_win\Scripts\python.exe main.py
```

```bash
# macOS
 git clone https://github.com/lizilaywer/PrivacyGuard.git
 cd PrivacyGuard
 python3.11 -m venv venv_macos_release
 ./venv_macos_release/bin/python3 -m pip install -r requirements.txt
 ./venv_macos_release/bin/python3 main.py
```

推荐优先使用 `.docx`；旧 `.doc` 依赖外部转换工具，转换能力与格式保留受本机环境影响。详细说明见 [Windows 构建指南](WINDOWS_BUILD_README.md) 与 [跨平台打包文档](docs/packaging/README.md)。

## 四步完成一次处理

1. **导入**：打开或拖入 PDF / Word；多份 Word 会进入批量入口。
2. **识别与标记**：选择需要的规则，运行智能扫描，用手动框选或关键词补充。
3. **复核**：逐页检查候选项，撤销误标，检查页眉页脚和书签。
4. **导出再检查**：另存为新文件，重新打开确认；PDF 可按需加密并导出报告。

**提取区域会取出原文，不带当前遮罩和导出密码。** 请先“回炉打开”提取件，再脱敏、设置密码并另存。

## 使用边界：对外分享前请读

这是辅助脱敏工具，不能保证任意文档自动达到匿名化要求。

- **Word**：扫描和写出共用 XML 内容映射，已补充超链接、嵌套表格、脚注尾注、文本框、批注、修订/隐藏/字段文字及属性；不代表所有 Office 扩展都已覆盖。图片像素、嵌入对象/宏、数据绑定和外部资源仍需另行处理；导出不重新加密。
- **PDF**：默认保持版式，不全面净化附加内容；可选择清理已支持的属性/链接/附件/动作，复杂内容会阻止该模式。纯图模式只复制最终页面像素，会丢失选字、书签、表单和签名功能，不能替代人工检查漏选区域。
- **本机残留**  草稿、撤销快照和解密临时文件可能包含原文。受密码保护的 PDF 结构快照保留加密，其他临时数据仍应妥善保管。关闭文档后可用“痕迹清理”检查。
- **规则与性能**：称谓算法不是通用 NER。Word 替换规则的正则已设置独立进程时间预算；其他历史自定义扫描正则不在该保护范围，仍应避免未经检查的复杂规则。OCR 默认模型/依赖不变，补查按需执行，不宣称任意文档零漏识别。

[升级前的独立审查](docs/current/INDEPENDENT_AUDIT_20261226.md)记录了问题与样本。[整改与复验结果](docs/current/REMEDIATION_RESULTS_20261226.md)说明哪些情形已经验证，哪些仍需人工核对。

## 给开发者

采用 **Python + PyQt6 + PyMuPDF + RapidOCR + python-docx**。桌面协调器位于 `main.py`；OCR、后台任务、面板和纯逻辑分别放在 `privacyguard/` 的独立模块中。版本唯一来源为 `version.txt`。

```powershell
.\venv_win\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv_win\Scripts\python.exe -m ruff check main.py privacyguard tests
powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1
.\venv_win\Scripts\python.exe main.py --self-test
```

v40.4.0 在 Windows 和 macOS 上各运行 1,035 项回归，分别通过 1,032 和 1,033 项。两端各缺两份本地样本，Windows 另跳过一项需要符号链接权限的检查。两端另跑 31 项界面测试和 17 项离线自检。各套检查有重叠，不能据此计算识别准确率。[查看验证记录](docs/current/REMEDIATION_RESULTS_20261226.md)。

[贡献指南](CONTRIBUTING.md) · [架构](ARCHITECTURE.md) · [开发约定](AGENTS.md) · [更新日志](CHANGELOG.md) · [安全反馈](SECURITY.md)

## 一起让它更好用

- 如果它帮助你少做了一次重复劳动，欢迎 **Star**，让更多有相同需求的人发现它。
- 反馈时请提供平台、软件版本、操作步骤和**虚构或充分匿名化的最小样本**，不要在公开 Issue 上传真实卷宗、密码或私人规则。
- 欢迎完善 Word 特殊内容处理、PDF 净化、跨平台验证、文档和匿名测试样本。

开发者：**汪立律师**。抖音、小红书、微信公众号统一名称：**池州有个汪律师**。

<details>
<summary>关注开发者，交流 AI 与法律实务</summary>

<img src="assets/wx_qrcode.png" alt="开发者微信公众号" width="180" />

</details>

## 许可与署名

PrivacyGuard 以 [GNU GPL v3](LICENSE)（仅第 3 版）授权，开发者与版权人是**汪立律师**。任何人都可以免费使用、修改和再分发；GPL-3.0 不禁止商业使用，商业性的使用和分发同样要满足下面的条件：

- 保留每个源文件开头的版权声明和 [NOTICE](NOTICE)；
- 修改过的版本写明“基于 PrivacyGuard 脱敏卫士修改”，说明改了什么，并按 GPL-3.0 提供完整源码；
- 修改版使用不同的名称和图标，不沿用“脱敏卫士 / PrivacyGuard”的品牌，除非取得书面许可。

署名、来源和名称这三条依据 GPL 第 7 条加入，全文见 [NOTICE](NOTICE)，其中也列出了本软件用到的第三方组件及其许可证。

如果借鉴了本软件的功能设计、界面或文档，希望（不是要求）在说明中注明出处。
