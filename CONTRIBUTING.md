# 贡献指南 | PrivacyGuard 脱敏卫士

> 欢迎为 PrivacyGuard 贡献代码、文档或问题反馈。本文档说明开发环境、代码规范、提交规范与发布流程。
> 任何编码前，请先阅读 [AGENTS.md](AGENTS.md)（项目开发指南，单一事实来源）。
> 多人 / 多机 / AI 接力前，先读 [docs/AI_COLLABORATION.md](docs/AI_COLLABORATION.md)
> 与 [docs/current/HANDOFF.md](docs/current/HANDOFF.md)。

当前版本读 `version.txt`。试用、验证、正式发布分别查[交接](docs/current/HANDOFF.md)、[开发日志](docs/current/DEV_LOG.md)和[状态](docs/current/STATUS.md)。

## 1. 项目定位

PrivacyGuard 是基于 Python + PyQt6 的 PDF / Word 文档智能脱敏桌面工具，采用 GPL-3.0（仅第 3 版）许可证；署名、来源与名称条款见仓库根目录的 [NOTICE](NOTICE)。

- 主运行入口：`main.py`（MainWindow 协调器）
- 共享模块包：`privacyguard/`（utils / ui / workers / ocr）
- 版本唯一来源：`version.txt`

详细架构说明见 [ARCHITECTURE.md](ARCHITECTURE.md)。

---

## 2. 开发环境准备

### 2.1 克隆与依赖

```powershell
git clone https://github.com/lizilaywer/PrivacyGuard.git
cd PrivacyGuard
python -m venv venv_win
.\venv_win\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2.2 平台约定

| 平台 | 解释器 | 主要用途 |
|------|--------|----------|
| Windows | `.\venv_win\Scripts\python.exe` | 主要开发 + 打包发布 |
| macOS | `./venv_macos_release/bin/python3` | 开发验证 + 打包发布 |

跨平台共享逻辑禁止在 `main.py` 与 `privacyguard/*` 各写一份，必须收敛到 `privacyguard/` 模块。

### 2.3 启动应用

```powershell
# Windows
.\venv_win\Scripts\python.exe main.py
# macOS
./venv_macos_release/bin/python3 main.py
```

---

## 3. 代码架构铁律（必读）

> 完整规则见 [AGENTS.md](AGENTS.md#architecture-rules-for-new-features铁律)。

新功能按领域独立开发。先定位现有入口和复用点。不得在主窗口添加方法，也不要把长函数移到一个新的杂项文件。具体放置、限制、异常流程和协作边界见 [开发与协作规程 §2–5](docs/AI_COLLABORATION.md)。

## 4. 开发流程

1. 依照 [AGENTS.md](AGENTS.md) 读取现场。确认任务分支、基线、现有改动、接口和文件负责人，记录回退点。需要恢复时查 [安全回退](ROLLBACK_GUIDE.md)。
2. 修复先用虚构样本复现问题，保留可重复的测试。新功能先明确集成入口、默认行为、取消、撤销和失败处理。先跑专项，再跑全量。
3. 在项目虚拟环境执行 `python scripts/check_architecture.py --tracked`、许可检查和[常用检查](AGENTS.md#common-commands)。暂存后重查清单。无 Git 的源码包省略 `--tracked`。
4. 按[协作规程 §6](docs/AI_COLLABORATION.md) 更新文档，清楚标明未覆盖的平台、数据和风险。

## 5. 测试规范

### 5.1 测试组织

- 单元测试：`tests/unit/`（参与 `unittest discover`，是 CI 与回归基线的来源）
- 失效/陈旧测试：`tests/legacy/`（不参与 discover，仅保留历史）
- 测试脚本：`scripts/run_regression.ps1`（Windows）｜ `scripts/run_regression.sh`（macOS/Linux）

### 5.2 新增测试要求

- 新功能或 bug 修复必须配套单元测试，放入 `tests/unit/test_xxx.py`
- 测试文件命名 `test_<主题>.py`，会被 `discover -s tests/unit` 自动纳入
- 涉及真实样本（如真实印章/签名 PDF）的测试必须提供合成样本兜底，保证干净检出机器上不 skip 即可验证语义
- 文件句柄、临时资源必须在 teardown 关闭，避免 `ResourceWarning`
- 新建的 `.py/.js/.css` 文件要带版权声明：写完后运行 `python scripts/license_headers.py apply` 自动补齐；已有的声明不要删

### 5.3 CI 流水线

[CI](.github/workflows/ci.yml) 使用 Windows 和 macOS 的 Python 3.11，检查架构、Ruff、编译、测试、许可、离线自检和版本。便携包构建有独立触发条件，按[检查清单](docs/current/RELEASE_CHECKLIST.md)实施。

## 6. 提交规范

### 6.1 提交信息格式

遵循 Conventional Commits 风格（参考最近提交）：

```
<type>(<scope>): <简短描述>

<可选正文，说明 why 与主要变更>
```

常用 `type`：

| type | 用途 |
|------|------|
| `feat` | 新功能 |
| `fix` | bug 修复 |
| `refactor` | 重构（不改外部行为） |
| `docs` | 文档变更 |
| `test` | 测试新增/修改 |
| `chore` | 构建/工具/配置 |
| `perf` | 性能优化 |

`scope` 示例：`P0-3` / `P1-2` / `readme` / `index` / `settings` / `ocr` 等，对应任务标识或模块名。

### 6.2 示例

```
feat(P0-3): introduce unified logging framework (cp95)
refactor(P1-2): extract seal/signature detection from ocr_worker to ocr/ modules (cp96)
docs(P2-1): sync PRIORITY_REMEDIATION_PLAN status markers
fix: settings nav highlight not updating on scroll to bottom (OCR section)
```

### 6.3 提交安全规则

- 不要提交 `config.json`（运行时本地配置，已 git-ignore）
- 不要提交 `.env`、凭证文件、大型二进制
- 不要使用 `git add -A` / `git add .`，按文件名添加
- 不要 `--no-verify` 跳过钩子，除非用户明确要求
- 不要 amend 已推送的提交，新建提交
- 不要删除源文件开头的版权声明、`NOTICE` 和首页的许可署名；`tests/unit/test_license_notices.py` 会检查

---

## 7. 版本管理

### 7.1 单一版本源

`version.txt` 是唯一版本源。`main.py` 和 `privacyguard.__version__` 均从该文件动态读取，禁止硬编码版本号。

### 7.2 升级版本的最少动作

1. 修改 `version.txt`
2. 运行 `python packaging/windows/scripts/generate_version_info.py` 重新生成 `version_info.txt`（**禁止手动编辑** `version_info.txt`，它会被脚本覆盖）
3. 手动更新 `README.md` 与 `packaging/*/scripts/README.txt` 中的版本号
4. 更新 `CHANGELOG.md`
5. CI 会校验四处版本一致性，任一不一致将导致 CI 失败

---

## 8. Pull Request 流程

1. 指明目标上游和已核对的基准提交。外部贡献者从上游基线建自己的主题分支。本机旧归档分支与发布线保持分开。
2. 按主题单独提交，提交前逐文件读差异，排除私有资料和构建产物。需要提交 PR 时只推送自己的主题分支并遵循[模板](.github/pull_request_template.md)。
3. 在目标分支合入后的状态再测试。提交 Pull Request 表示同意贡献按本项目的 GPL-3.0-only 和 `NOTICE` 附加条款授权。

## 9. 问题反馈与联系

通过 GitHub Issues 提交版本、系统、最小虚构复现和预期结果。不要提交原始日志、真实卷宗、路径、个人配置或密钥。安全问题先看 [SECURITY.md](SECURITY.md)。

抖音、小红书和微信公众号均为“池州有个汪律师”。

## 10. 行为准则

本项目遵循 GPL v3 开源精神，欢迎善意、建设性的交流。对反馈保持耐心，对代码保持严谨。
