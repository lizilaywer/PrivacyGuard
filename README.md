<div align="center">

![PrivacyGuard：先脱敏，再上传](assets/showcase/banner.svg)

# PrivacyGuard · 脱敏卫士 · 经典外观版

**先脱敏，再上传。让 PDF / Word 的隐私处理在本机完成。**

一个由中国基层律师从真实文书工作需求出发、借助 AI 持续开发的开源桌面工具。

[![CI](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/release-v40.4.7-167d89)](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![Desktop](https://img.shields.io/badge/desktop-Windows%20%7C%20macOS-526479)](#下载与运行)
[![Stars](https://img.shields.io/github/stars/lizilaywer/PrivacyGuard?style=social)](https://github.com/lizilaywer/PrivacyGuard/stargazers)

[官网](https://lizilaywer.github.io/privacyguard-site/) · [下载与运行](#下载与运行) · [更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html) · [功能一览](#功能一览) · [使用手册](user-guides/用户使用手册.md) · [English](README_EN.md) · [反馈问题](https://github.com/lizilaywer/PrivacyGuard/issues)

**[下载 Windows x64](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-v40.4.7-Classic-Windows-Portable.zip)　·　[下载 macOS 苹果芯片版](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-40.4.7-Classic-macOS-arm64-portable.zip)**

[切换到清风蓝](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7)　·　[版本说明与校验文件](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7-classic)　·　[新手指南](https://lizilaywer.github.io/privacyguard-site/download.html#first-run)

</div>

## 为什么做脱敏卫士

律师在整理卷宗、分享裁判文书、准备培训材料，或使用 AI 辅助工作时，经常需要先处理姓名、手机号、证件号和账户等信息。逐页查找费时，扫描件又不能直接搜索。

PrivacyGuard 把**智能扫描、手动补充、预览检查和导出**放进同一个本地工作台，帮助你在资料分享之前完成必要的隐私处理。核心文档处理不需要云端模型或 API Key；OCR 使用本地模型。安装依赖、下载软件以及主动打开反馈或在线手册仍需要网络。

它来自实际工作中的需要，也欢迎更多使用者带着匿名样本、问题和改进一起参与。

## 看看实际界面

### v40.4.7 · 经典工作台

![经典工作台左侧为页缩略图，中间为虚构的授权委托书，右侧为逐项复核区](assets/showcase/pdf-v40.4.7.webp)

从左侧缩略图选页，在中间查看遮罩，点右边的复核项检查原文。缩小窗口后，**提取**和**截去**仍在 PDF 顶栏。以下为 Windows 实机截图，材料均为虚构示例。

| 提取原文，分段排成新文档 | 截去中间一段，查看拼接处 |
| --- | --- |
| ![左侧原页和右侧提取结果](assets/showcase/extract-v40.4.7.webp) | ![选择范围和截去预览](assets/showcase/crop-v40.4.7.webp) |
| 新建结果页、移动或替换片段，导出前核对页序。 | 确认前看剩余高度和上下两段的衔接，操作可撤销。 |

> **不要把提取件直接当作脱敏件发送。** 提取会保留原文，不继承工作台的遮罩和导出密码。提取时要保存脱敏后的主文件，请点 **更多 → 导出主文档**。要处理提取件，请回炉打开后重新脱敏并检查成品。

| [首页与四个入口](assets/showcase/home-v40.4.7.webp) | [Word 原文与结果](assets/showcase/word-v40.4.7.webp) | [分类设置](assets/showcase/settings-v40.4.7.webp) |
| --- | --- | --- |
| ![拖入文件或选模式](assets/showcase/home-v40.4.7.webp) | ![Word 双栏](assets/showcase/word-v40.4.7.webp) | ![规则与设置](assets/showcase/settings-v40.4.7.webp) |

**选择外观**　本页为经典外观。[经典外观版](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7-classic)保留熟悉的视觉布局，两版共用 v40.4.7 的文档处理、识别、遮罩和导出逻辑。请分别解压到独立目录。原始[改版前源码快照](https://github.com/lizilaywer/PrivacyGuard/tree/pre-ui-40.4.7)供对照，缺少后续交互修复。只想换外观时请选择同版本的经典版。

[分步操作](user-guides/用户使用手册.md#desktop407) · [复验范围](docs/current/RELEASE_AUDIT_20261230_V4047.md) · [更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-7)

<details>
<summary>以往版本图解 · 水印、印章、方向、跨行与导出</summary>

### v40.4.6 · 纸面上看不见的水印，也要检查

有些 PDF 把姓名和证号一直铺到纸面外。打开文件后点 **是，去水印**，程序会检查全文。能确认属于同一组的页外文字也会一起去除。没有自动提示时，仍可从工具栏手动检查。

| 打开时，右上角提示发现水印 | 确认后，清单和表格仍然保留 |
| --- | --- |
| ![虚构移交清单上的斜排证号水印](assets/showcase/watermark-before-v40.4.6.png) | ![去除重复水印后，表格和移交说明均保留](assets/showcase/watermark-after-v40.4.6.png) |

界面按可见位置计数。图中显示 16 处，文件里另有 9 处在纸面外。遇到无法分离的内容，软件会提示复核。**正文里的同名同号仍要另行脱敏**，印进扫描底图的水印也会保留。

[操作图解](user-guides/用户使用手册.md#watermark) · [速度与复验](docs/current/RELEASE_AUDIT_20261229_V4046.md) · [官网更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-6)

### v40.4.5 · 淡章已经遮好，旁边的签名呢？

下图是一张虚构申请表。左边的章已经遮住，右边的签名还在橙框里。**橙框里的笔迹仍会出现在导出文件里，确认后才会遮住。**

![虚构申请表中，淡章已遮住，复核栏放大显示一处待确认的签名](assets/showcase/ink-review-v40.4.5.png)

1. 在通用规则里勾选 **印章（PDF）** 和 **签名手印（PDF）**，照常扫描。
2. 单击复核栏的待确认项，对照原图检查章圈、签字两端和相邻文字。合适就点 **确认**，不合适就排除并手动补框。
3. 导出后重新打开。遇到无法单独清除的绘图线条，软件会提示将受影响的页面转为图片，该页文字将无法选取。

灰黑手印、残章和自由书写仍可能漏检，红色图标可能误报。旧版导出的电脑绘制签章可能在黑框下保留原线条，建议从原件重新处理敏感文件。

[看操作图解](user-guides/用户使用手册.md#ink) · [查看复验结果](docs/current/RELEASE_AUDIT_20261229_V4045.md) · [官网更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-5)

### v40.4.4 · 水印压住了金额，怎么再查一遍？

<table>
<tr>
<td width="190" align="center"><img src="assets/showcase/ocr-review-v40.4.4.png" width="168" alt="虚构扫描件，橙框圈住金额 5000，旁边的元字在框外"></td>
<td valign="middle">

**这份虚构扫描件里，最后一行的「5000」漏读了。**

1. 照常使用 **智能脱敏** 或框选后全文查找。
2. 打开 **脱敏复核 → 本页抗水印补查**。
3. 点一条待确认结果，看原图橙框。金额圈全了、旁边的「元」还在框外，再点 **确认**。

**待确认的位置不会随导出自动遮住。** 跨行词请核对两段，确认后两段都遮，替换文字只写一次。深色水印和相邻笔画仍可能干扰识别，必要时请手工补框。

[图文步骤](user-guides/用户使用手册.md#reread) · [查看样本对照与局限](docs/current/RELEASE_AUDIT_20261228_V4044.md)

</td>
</tr>
</table>

### v40.4.3 · 打开 PDF，先看一眼水印提示

拖入卷宗，先看到第一页。发现疑似水印时，点 **“是，去水印”** 就能检查全文。想先看文件，点 **“暂不处理”**，或直接继续阅读。

| 打开后，标题旁提示发现水印 | 确认后，三段正文保留，可撤销 |
| --- | --- |
| ![虚构会议纪要上斜印着“仅供内部使用”，标题旁提供两个选择](assets/showcase/watermark-open-v40.4.3.png) | ![同一份虚构纪要去除浅蓝文字，保留正文，顶部显示处理结果](assets/showcase/watermark-result-v40.4.3.png) |

打开时最多抽查 6 页，不调用 OCR。没有提示也能从 **“更多 → 去水印”** 手动查全文。只改工作副本，无法分离的底图水印会保留。导出前请核对正文、印章和遮罩。[看操作说明](user-guides/用户使用手册.md#watermark) · [查看对照测试](docs/current/RELEASE_AUDIT_20261228_V4043.md)

### 第 2 页横着扫进来了，还能找全关键词吗？

照常输入 `凭证`，点 **智能脱敏**。下面这份虚构材料的第 2 页是横放的。软件按文字方向读出两处“凭证”，把遮罩放回原页。打开 **脱敏复核 → 查看识别方向**，就能对照检查。

| 原方向 · 这页横放 | 左转 90° 预览 · 核对两处“凭证” |
| :---: | :---: |
| ![横放的扫描页上有两处绿色边框](assets/showcase/scan-original-v40.4.2.png) | ![预览转正，同一页的两处凭证都在绿色边框内](assets/showcase/scan-direction-v40.4.2.png) |

**预览里看得到原文，方便核对字边。** 绿框表示已有遮罩，橙框仍要确认。想保留原排版，直接关闭窗口。想把成品也转正，点 **按预览旋转本页**，或核对后批量转正方向明确的页面。字迹模糊、同页方向混杂时，请到原页补查。

[查看操作步骤](user-guides/用户使用手册.md#direction) · [本版图文更新](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-2)

### “提”在行尾，“交”在下一行，怎么一起遮住？

在自定义关键词里输入 `提交`，或框选一处完整的“提交”，勾选全文查找。软件会在扫描结束后显示需要确认的跨行位置。每张卡片把同一个词的两段放在一起，方便你看清上下文。

![虚构的申请材料中，三处已遮住，两处跨行的“提交”等待确认](assets/showcase/wrap-confirm-v40.4.1.png)

**图中这份材料有 5 处“提交”。** 同行的 3 处已经遮住。核对两张卡片里的橙框后，点 **同时遮住这 2 处**，即可遮住剩余的四个字。如果输入 `提交|甲`，每处只写一个“甲”。

只想处理其中一处，可以点 **逐条复核**。关掉窗口后，从 **复核 → 预览跨行位置** 再打开。一次最多显示两处，请继续检查剩下的候选。**未确认的位置在导出时仍然可见。**

### 逐条核对跨行姓名

下图是虚构的庭审笔录。“顾予”在上一行最右侧，“宁”在下一行最左侧。输入 `顾予宁|某甲` 并扫描，选择逐条复核。点一次 **确认**，两段都遮住，替换词“某甲”只写一次。同一页的“顾予安”原样保留。

![Windows 实拍。虚构庭审笔录里同一个名字的两段同时定位，右侧可放大核对](assets/showcase/wrapped-review-v40.4.png)

**有疑问就对照原文。** 点“定位”看上下文，误配时点“排除此处”。PDF 跨行候选在确认前不会遮罩。跨页、分栏和表格要逐处核对。Word 支持同一段内的软换行，图片里的文字要另行处理。

[查看操作说明](user-guides/用户使用手册.md) · [查看本版验证范围与限制](docs/current/STATUS.md)

### 常用流程与复核栏

常用操作仍是“打开 → 脱敏 → 复核 → 导出”。新增的侧栏平时收起，可定位、确认或只排除某一处，并支持撤销；小字/二维码补查只生成候选，确认后才加遮罩。

![v40.3 复核栏，使用虚构文档](assets/showcase/review-v40.3.png)

<details>
<summary>查看三种导出方式与规则模板</summary>

![PDF 导出方式与附加内容清点](assets/showcase/export-options-v40.3.png)

![规则模板与逐文件设置入口](assets/showcase/templates-v40.3.png)

导出时如发现作者等文档属性、裁边外内容、附件、链接或表单，软件会提示选择处理方式。模板可导入/导出，逐文件规则与精确词编号均为可选。详细例子见 [v40.3 快速说明](user-guides/v40.3安全升级快速说明.md)。

</details>

</details>

[观看两分钟操作快闪（B站）](https://www.bilibili.com/video/BV1NPDYB4EP1)

## 功能一览

| 工作场景 | 已实现的能力 |
| --- | --- |
| 扫描件抗水印识别 | 可单页补查。新增位置先看原图，确认后才遮罩，保留扫描底图 |
| PDF 去水印 | 首屏后提醒，确认后检查全文，处理可分离的文字水印和部分水印批注。支持取消、撤销和重做 |
| 扫描页方向 | 自动判断横放、倒置的文字方向，原页定位，可预览、按页或按建议批量转正、撤销 |
| 跨行复核 | 同栏相邻行按完整词定位，自定义关键词和框选查全文可预览并一起确认。手机号和启用后的称谓人名可逐条复核 |
| PDF 智能扫描 | 文字层搜索、扫描页 OCR、混合页文字层与图像块处理；证件、手机、邮箱、银行卡等内置规则，部分规则含校验位复核 |
| 手动精确处理 | 框选遮罩、黑白及自定义颜色、关键词全文定向遮罩、撤销与重做 |
| 法律文书辅助 | 称谓锚定的人名与部分机构名规则、名称跨页传播；印章与手印检测、淡红章与签字栏笔迹补查。请逐项复核 |
| PDF 页面编排 | 多页网格、旋转、插页、删页、纵向区域提取与截去、书签浏览与编辑 |
| PDF 导出 | 对选中区域执行内容移除及图像像素处理；可选 AES-256 打开/编辑密码、脱敏统计报告 |
| Word 替换 | 正文、嵌套表格、页眉页脚、超链接与软换行。支持精确词、正则规则、手动标记和双栏预览 |
| Word 批处理 | 共用规则或逐文件指定规则。区分未设规则、零命中、图片待核对、跳过和失败 |
| 配套工具 | 图片排序合并 PDF、全文搜索、会话草稿恢复、临时文件及痕迹清理 |

> 称谓人名规则默认关闭，按需启用；规则识别和 OCR 都可能误判或漏判。全文搜索对混合页图像内容的覆盖与智能脱敏管线不同，不能把“搜索不到”当作“没有敏感信息”。

## 下载与运行

### 直接使用

**[v40.4.7 经典外观版](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.7-classic)**　请下载对应平台的 ZIP 并完整解压，无需另装 Python。打开前可对照同名的 SHA-256 文件核验。

| 平台 | 便携包 | 校验文件 | 如何运行 |
|---|---|---|---|
| Windows 10 / 11，64 位 | [下载 Windows ZIP](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-v40.4.7-Classic-Windows-Portable.zip) | [SHA-256](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-v40.4.7-Classic-Windows-Portable.zip.sha256) | 运行 `PrivacyGuard\PrivacyGuard.exe`，程序未签名 |
| macOS 14 及以上，Apple Silicon | [下载 macOS ZIP](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-40.4.7-Classic-macOS-arm64-portable.zip) | [SHA-256](https://github.com/lizilaywer/PrivacyGuard/releases/download/v40.4.7-classic/PrivacyGuard-40.4.7-Classic-macOS-arm64-portable.zip.sha256) | 打开 `PrivacyGuard.app`，临时签名，未公证，不支持 Intel Mac |

首次使用请看[官网下载页](https://lizilaywer.github.io/privacyguard-site/download.html)和[跨行复核示例](https://lizilaywer.github.io/privacyguard-site/updates.html#v40-4-1)。升级时建议保留原文件夹，新版解压到新目录。

- **需要回退时**　请保留原件，完成当前复核并另存。建议先下载 [v40.4.6](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.6)、[v40.4.5](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.5) 或 [v40.4.4](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.4) 并独立解压。更早版本有 [v40.4.3](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.3) 或 [v40.4.2](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.2)。[v40.4.1](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.1) 和 [v40.4.0](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.4.0) 均保留 Windows 和 macOS 便携包及校验文件。
- 更早版本保留 [Windows v40.3.7](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.3.7-windows) 和 [macOS v40.3.7](https://github.com/lizilaywer/PrivacyGuard/releases/tag/v40.3.7)。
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

v40.4.7 的离线自检核对平铺水印、页外副本和去除后的正文，也会执行印章与手写复核、导出后原绘图线条检查。原有自检覆盖水印补读、排除后恢复、原图核对、撤销和导出检查。继续验证四种扫描方向、导出位置、跨行确认前后的遮罩数量、两段位置和整词替换。回归结果只说明已测试的场景，不能据此推算其他文档的识别准确率。[查看本版验证记录](docs/current/STATUS.md) · [查看自动构建](https://github.com/lizilaywer/PrivacyGuard/actions/workflows/ci.yml)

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
