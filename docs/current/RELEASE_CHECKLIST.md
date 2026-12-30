# 定版检查清单（RELEASE CHECKLIST）

cp89(D5): 每次定版（vX.Y.Z）按序执行，防漏步。

发布线通过独立分支验证。提交以 `verify-portable:` 开头时触发两端构建，保留验证产物 7 天，不自动发布。核对两个平台的构建、解压自检、SHA-256 和许可证后，把两个 ZIP 和两个同名 .sha256 先传到同一份草稿。逐项核对 GitHub 返回的文件名、大小和摘要后再公开。不可变发布无法事后补上传。见[本轮复验](REMEDIATION_RESULTS_20261226.md)。

正式发布后立即运行 `gh workflow run sync-releases.yml -R lizilaywer/privacyguard-site --ref main`，核对[官网更新记录](https://lizilaywer.github.io/privacyguard-site/updates.html)、首页与下载页。网站定期补查。网盘需要另行上传和核验，不能沿用 GitHub 的文件摘要。

## 1. 回归锁基线

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1
```

- 必须 `OK`（允许既定 skip）；记录 `Ran N` 数字与上一基线对比，增减须能解释

## 2. 版本源与生成资源

- `version.txt` → 新版本号（唯一来源）
- 运行 `python packaging/windows/scripts/generate_version_info.py` 自动生成 `version_info.txt`，禁止手工修改版本资源

## 3. 文档同步（按触发事件）

| 文件 | 更新内容 | 触发 |
|---|---|---|
| `version.txt` | 新版本号（唯一来源） | 版本 |
| `packaging/windows/config/version_info.txt` | 由脚本生成，禁止手改 | 版本 |
| `CHANGELOG.md` | 新版本段（cp 编号 + 功能/修复 + 质量 + 文件汇总） | 版本 |
| `docs/current/STATUS.md` | 顶部新节（状态 + 发布概要 + 验证/未验证） | 版本/行为 |
| `docs/current/DEV_LOG.md` | 顶部新条（改了什么/文件/验证/交接） | 任何改动 |
| `docs/current/HANDOFF.md` | 分支、HEAD、未提交、未验证、下一位注意 | 任何改动 |
| `AGENTS.md` | 状态行和专题链接 | 版本/能力 |
| `ARCHITECTURE.md` | 版本引用与模块表 | 版本/模块 |
| `CONTRIBUTING.md` | 核对开发入口和测试链接 | 版本 |
| `README.md` / `README_EN.md` | 版本徽章、下载链接、功能表 | 版本/用户可见 |
| `docs/current/AGENT_CONTEXT.md` | 能力详解 + 检查点条目 | 能力 |
| `docs/current/PROJECT_STRUCTURE.md` | 目录树与模块清单 | 模块 |
| `packaging/*/scripts/README.txt` | 版本与运行要求 | 版本 |

> `CLAUDE.md` 是指向 `AGENTS.md` 的指针，不再维护状态行。
> 计数类数字必须带 `as of vX.Y.Z`；没有把握就写“约”或省略。
> 细则与模板见 `docs/AI_COLLABORATION.md` §6 / §8。

## 4. rollback_journal.md

- 本批次各 cp 条目：backup 位置 / changes / verification / rollback 步骤

## 5. 暂存和提交

1. 先确认任务分支、上游、授权、全量测试、未跟踪和已暂存文件。只用 `git add -- <本次明确文件>`。禁止全量添加、强制添加忽略文件或提交样本及私人记录。
2. 核实 `git diff --cached --name-only`、`git diff --cached` 和 `git diff --cached --check`。执行 `python scripts/check_architecture.py --tracked`、`python scripts/license_headers.py check`。
3. 仅提交审完的内容。实测基线、待合入提交、构建来源和发布目标需一致。试用不打正式标签。获得发布授权并核对目标后才执行正式标记和对外操作，保留历史附件。

## 6. 提交后

- `git status` 干净
- 未推送远程（用户说 push 才 push）
- `docs/current/HANDOFF.md` 已记录发布后的现场（HEAD、标签、未验证项）

## Windows 和 macOS 便携检查

- Windows 从干净源码或已校验的资料包运行 `packaging/windows/scripts/build_portable.py`，核对版本、x64 二进制、依赖版本、许可、私有数据、冻结自检、CRC 和 SHA256。解压完整目录后再次启动自检。
- 两端运行 `python main.py --self-test`、`python -m unittest tests.integration.test_pdf_navigation_gui`。回归内已嵌入集成子进程，请不要把两套用例数直接相加。
- 对照上传的 ZIP 和本地校验文件。确认只包含运行所需的图标、交互脚本、模板等，核对 `LICENSE`、`NOTICE` 和源码地址。
- 交付前用虚构姓名实测跨行确认、取消、邻字、Word 图片提示、导出和重开。

### macOS 便携门禁

- 使用 `build_portable.sh` 的独立解释器，不能靠失效 activate 回退宿主 Python。
- 全包 Mach-O minOS <= Info.plist 声明，且无 /opt/homebrew、/Users 等外部私有绝对依赖。
- 不含 config.json、日志、草稿；正常启动之后签名仍有效。
- ZIP 必须解压复验签名并执行 `--self-test`；只通过源码单测不够。
- 报告明确已知扫描盲区、真机系统范围、是否公证；没有用户授权不为完成清单自动提交/推送。
