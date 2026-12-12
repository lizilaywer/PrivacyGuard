# 多 AI / 多机协作规程 | PrivacyGuard

> 适用对象：Codex、Claude Code、ZCode 等任何在本仓库工作的 AI 代理，以及在不同电脑、
> 不同操作系统上接力的维护者。
> 本文档规定四件事：**从哪开始读、东西放哪、改完怎么记、交接怎么写**。
> 它不规定“用什么方案实现”——设计上的发挥不受限制，记录上的自由为零。

最后更新：2026-12-12 ｜ 基线：v40.3.7 ｜ 维护者：汪立

---

## 0. 三条底线

1. **代码是事实，文档是地图。** 两者冲突时以代码为准，并在同一次会话里修正文档。
2. **没有记录的改动等于没发生。** 任何改动都要落进 `DEV_LOG.md`；跨机交接必须更新
   `HANDOFF.md`。
3. **不碰别人的未提交工作。** 看到 `git status` 里有你不认识的改动，先问，
   不要 `stash` / `reset` / `checkout` / `clean`。

---

## 1. 每次会话开始：按顺序读（渐进式，不要一次读全）

| 步骤 | 读什么 | 目的 | 预算 |
|---|---|---|---|
| 0 | `git branch --show-current`、`git status -sb`、`git log -1 --oneline`、`cat version.txt` | 先确认自己在哪条线、哪个提交、有没有别人的未提交改动 | 10 秒 |
| 1 | `AGENTS.md` 全文 | 铁律：模块放置、版本源、许可证、配置回填 | 约 350 行 |
| 2 | `docs/current/HANDOFF.md` | 上一位留下的现场：分支、HEAD、未提交改动、未验证项 | 全文，< 60 行 |
| 3 | `docs/current/STATUS.md` **顶部 1–2 节** | 最新状态与发布事实 | 只读顶部 |
| 4 | `docs/current/DEV_LOG.md` **最新 1 条** | 上一次改了什么、怎么验证的 | 只读最新 |
| 5 | 按任务路由（见 §7） | 只打开相关的计划/审计/打包文档 | 按需 |

**禁止**：

- 顺序通读 `CHANGELOG.md`（160KB+）、`rollback_journal.md`（76KB+）、
  `docs/current/AGENT_CONTEXT.md`（背景，220 行）。需要时用 `rg` / `head` 定位。
- 凭记忆假设版本号、行数、分支名。先读 `version.txt` 和 `HANDOFF.md`。

### 1.1 分支模型（先看懂再动手）

```text
本地 main ── 完整开发史，归档线；不用于日常开发
    │  快照式合并（单向）
    ▼
codex/github-publication ── 对外发布线 = origin/main；历史可被整理/重写
    └── codex/<topic> ── 短期任务分支，用完即删
```

- **日常开发在发布线或任务分支上做**，除非 `HANDOFF.md` 明确说明当前在另一条线。
- **不要在两条线之间做双向 merge。** 本地 `main` 与发布线自 2026-11-02 起各走各的；
  把 `main` 合进发布线会把 100 多个本地提交带进对外历史，破坏“干净展示线”。
- **不要 force-push 任何共享分支。** 发布线的历史整理由维护者单独执行，并在
  `HANDOFF.md` 记录。
- 从 `codex/github-publication` 推送时，本地分支名与上游 `main` 不同，直接
  `git push` 会被 `push.default=simple` 拒绝。用 `git push origin HEAD:main`；
  或在本仓库执行一次 `git config push.default upstream`（只影响本仓库）。
- 动手前若 `git status` 显示 `ahead/behind`，先记录到 `HANDOFF.md` 再决定，
  不要自动同步。

---

## 2. 每次会话结束：必做清单（Definition of Done）

按改动类型打勾，缺一项视为未完成：

- [ ] **代码**：新逻辑放在 `privacyguard/` 的独立模块；`main.py` 只加接线
      （铁律见 `AGENTS.md`）。
- [ ] **测试**：新增/修改逻辑有对应单测；GUI 改动跑离屏冒烟；记录
      `Ran N` / passed / skipped。
- [ ] **DEV_LOG**：在 `docs/current/DEV_LOG.md` **顶部**加一条，格式见 §8。
- [ ] **HANDOFF**：更新 `docs/current/HANDOFF.md`（分支、HEAD、未提交文件、未验证项）。
- [ ] **STATUS**：只有“行为/发布状态变化”才在 `STATUS.md` 顶部加节；纯内部重构不加。
- [ ] **CHANGELOG**：只有用户可感知的变化或版本号变化才加；纯文档/重构不加。
- [ ] **计数类文档**：改了会过期的数字（行数、测试数、模块数）时同步更新，
      并带上 `as of vX.Y.Z`。
- [ ] **许可证头**：新建 `.py/.js/.css` 后运行 `python scripts/license_headers.py apply`。

> 文档改动本身也要记录：在 `DEV_LOG.md` 写清“改了哪些文档、为什么、哪些数字已核对”。

---

## 3. 文件存放规则

### 3.1 代码

沿用 `AGENTS.md` 的铁律，这里只补常被违反的对照表：

| 要写的东西 | 放哪 | 不要放哪 |
|---|---|---|
| 新后台线程 | `privacyguard/workers/<name>_worker.py` | `main.py` 里定义 QThread |
| 新弹窗 | `privacyguard/ui/dialogs/<name>_dialog.py` | `main.py` 内联 QDialog |
| 新面板 | `privacyguard/ui/panels/<name>_panel.py` | mixin 里堆布局 |
| 纯算法/转换 | `privacyguard/utils/` 或 `privacyguard/ocr/` | `main.py`、mixin |
| 仅与主窗口状态深度耦合的编排 | `privacyguard/ui/mixins/`，docstring 写接口契约 | 无契约的 `self.xxx` 穿透 |

### 3.2 文档

| 类型 | 位置 | 命名 |
|---|---|---|
| 当前状态（新在上） | `docs/current/STATUS.md` | 固定 |
| 变更日志（新在上） | `docs/current/DEV_LOG.md` | 固定 |
| 交接现场 | `docs/current/HANDOFF.md` | 固定 |
| 评估/改进计划（待决策） | `docs/current/` | `TOPIC_PLAN_YYYYMMDD.md` |
| 审计/评估报告 | `docs/current/` | `TOPIC_AUDIT_YYYYMMDD.md` |
| 已完成批次记录 | `docs/current/` | `TOPIC_COMPLETION_YYYYMMDD.md` |
| 对外用户手册 | `user-guides/` | 中文名允许 |
| 打包说明 | `docs/packaging/` | 固定 |
| 市场/宣传 | `docs/marketing/` | 固定 |
| 过程日记（非必需） | `docs/diary/` | `YYYYMMDD_主题.md` |
| 历史归档 | `docs/archive/` | 只进不出 |

规则：

- 新建的 `docs/current/*` 文档必须在 `AGENTS.md` 的路由表里加一行，否则下一位找不到。
- 文件名用 ASCII（`TOPIC_PLAN_...`），中文只用于 `user-guides/`；日期一律 `YYYYMMDD`。
- 同一主题的旧计划不要删除，在文件头标注“已被 XXX 取代”。
- **禁止**在仓库根目录创建临时 md/txt/py、截图、测试产物、真实卷宗。
  `config.json`、`venv*`、`releases/` 已被 `.gitignore` 覆盖，不要强行提交。

---

## 4. 修改准则

1. **保留溯源标记**：`cpNN` 编号、中文提示语措辞、许可证头，重构时不得清理。
2. **版本号只改 `version.txt`**，然后运行
   `python packaging/windows/scripts/generate_version_info.py`；
   禁止手改 `version_info.txt`。
3. **新增嵌套配置键**必须同时登记 `main.py` 的 `_CONFIG_BACKFILL_KEYS`
   （老用户升级路径，CI 是干净检出，测不到）。
4. **不做无关重排**：不整文件格式化、不改无关注释、不替换引号风格。
   diff 越小，别人越好接。
5. **一次会话一个主题**：修 bug 不顺手加功能；加功能不顺手改主题系统。
   跨主题改动拆成多个提交。
6. **冲突时以代码为准**：发现文档与代码不符，先改文档并在 `DEV_LOG.md` 说明；
   不要为了让文档“正确”去改代码。
7. **高风险文件最后改、最小改**：`main.py`（约 1 万行）、`AGENTS.md`、
   `STATUS.md`、`DEV_LOG.md`、`version.txt` 是撞车高发区。
   动手前确认没有别人的未提交改动。
8. **不删除别人的分支/未提交文件**；不执行 `git reset --hard`、`git clean -fd`、
   `git checkout -- .`，除非确认这些改动属于你自己。

---

## 5. 多机协作

### 5.1 每台机器的“身份卡”

工作前在 `HANDOFF.md` 里能查到：操作系统、解释器路径、分支、HEAD、`version.txt`。
提交信息或 `DEV_LOG.md` 中注明平台（Windows / macOS），因为两边命令和编码不同。

| 平台 | 解释器 | 回归脚本 |
|---|---|---|
| Windows | `.\venv_win\Scripts\python.exe` | `powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1` |
| macOS | `./venv_macos_release/bin/python3` | `./scripts/run_regression.sh` |

### 5.2 平台差异的已知坑

- **CI 是英文 Windows**：标准输出 `cp1252`，打印中文的脚本可能崩；
  按字节比对文件的测试会被 CRLF 影响。推送前用
  `PYTHONIOENCODING=cp1252` 跑相关测试，或用
  `git clone file://<仓库路径> <临时目录>` 模拟干净检出。
- **路径**：不要硬编码本机账户目录；可选样本路径走环境变量
  （如 `PRIVACYGUARD_SIGNATURE_SAMPLE`）。
- **换行**：不要批量转换 CRLF/LF；改文件时保持原样。
- **中文**：源码/文档一律 UTF-8；终端输出用 ASCII 转义兜底。

### 5.3 交接未提交的工作

如果必须在一台机器上留下未提交改动：

- 在 `HANDOFF.md` 的“未提交文件”里逐条列出路径和意图；
- 不要 `stash`（下一位看不到）；
- 不要假设下一位会保留你的工作区——他应当先读 `HANDOFF.md` 再动手。

---

## 6. 文档同步矩阵（防“更新了没记录”）

| 触发事件 | 必须同步的文件 | 验证方式 |
|---|---|---|
| 版本号变化 | `version.txt` → `version_info.txt`（生成）→ `CHANGELOG.md` → `STATUS.md` → `DEV_LOG.md` → `AGENTS.md` Status 行 → `ARCHITECTURE.md` 头部 → `README.md` / `README_EN.md` → `CONTRIBUTING.md` 头部 → `packaging/*/scripts/README.txt` | CI 版本一致性 + 人工核对数字 |
| 行为/发布状态变化 | `STATUS.md` 顶部新节 + `DEV_LOG.md` 新条 | 人工 |
| 新增模块/目录 | `ARCHITECTURE.md` 模块表 + `PROJECT_STRUCTURE.md` 树 + `AGENTS.md` Main Files | `rg` 确认路径存在 |
| 新增文档 | `AGENTS.md` 路由表一行 | 人工 |
| 测试基线变化 | `AGENTS.md` 基线数字 + `DEV_LOG.md` 记录 `Ran N` | 跑一次回归核对 |
| 用户可见功能 | `user-guides/` 或 `README.md` 功能表 | 人工 |

**计数规则**：任何行数/测试数/模块数都必须带 `as of vX.Y.Z`。
没有把握就不写具体数字，写“约”或省略。

---

## 7. 任务路由（按需读，不要全读）

| 任务 | 先读 |
|---|---|
| 恢复工作 | `HANDOFF.md` → `STATUS.md` 顶部 → `DEV_LOG.md` 最新 |
| 发布/版本同步 | `CHANGELOG.md` 顶部 → `version.txt` → `RELEASE_CHECKLIST.md` |
| 回滚/恢复 | `ROLLBACK_GUIDE.md` → `rollback_journal.md`（按 cp 号定位） |
| 架构/模块放置 | `ARCHITECTURE.md` → `AGENTS.md` 铁律 |
| 改进/技术债评估 | `docs/current/IMPROVEMENT_PLAN_20261212.md` |
| 打包 | `docs/packaging/README.md` |
| 安全边界 | `SECURITY.md` → `docs/current/RELEASE_AUDIT_20261024.md` |

---

## 8. 模板

### 8.1 DEV_LOG 条目

```md
## YYYY-MM-DD - 一句话主题（版本号是否变化）

- 改了什么：行为层面的变化，不写文件清单流水账。
- 涉及文件：`path/a.py`、`path/b.md`（只列关键文件）。
- 验证：命令 + 结果（`Ran N, passed N, skipped N`）；未验证的明确写“未验证”。
- 交接：未提交/未合并的状态，下一位需要注意什么。
```

### 8.2 HANDOFF 条目（整文件覆盖，控制在 60 行内）

```md
# 交接现场
- 最后更新：YYYY-MM-DD HH:MM（平台 / AI 代理）
- 分支 / HEAD / 版本：
- 本次已完成：
- 未提交改动（逐文件）：
- 未验证项：
- 下一位注意：
```

### 8.3 提交信息

- 发布线：`fix: …` / `feat: …` / `docs: …` / `chore: …` / `release: …`，
  一行说清“改了什么、为什么”。
- 保留 `cpNN` 编号（若有）。

---

## 9. 例外与修订（不限制发挥）

- 本规程只管“放置、记录、交接”，不管“方案选择”。实现思路、库选择、算法设计
  可以自由发挥；只要改动可追溯、可复现、可交接。
- 如果某条规则挡住了更好的方案：**在同一批改动里修订本文档并说明理由**，
  不要静默绕过。修订本身也写进 `DEV_LOG.md`。
- 规则之间冲突时，优先级：安全/许可证 > 代码事实 > 本规程 > 历史文档。

---

## 10. 交接前 60 秒自检

1. `git status -sb` 干净，或已在 `HANDOFF.md` 说明。
2. `DEV_LOG.md` 顶部是你这条。
3. `HANDOFF.md` 的 HEAD 和分支与当前一致。
4. 跑过一次相关测试并记下数字。
5. 改过的文档里没有过期数字。
6. 没有在根目录留下临时文件。
