# 交接现场

- 最后更新：2026-12-12（Windows 11 / ZCode）
- 分支 / HEAD / 版本：`codex/github-publication` / `ee88bf2` / `40.3.7`（= origin/main）
- 本次已完成：文档治理落地。
  - 新增 `docs/AI_COLLABORATION.md`（多 AI / 多机协作规程）。
  - 新增本文件 `docs/current/HANDOFF.md`（交接现场）。
  - 新增 `docs/current/IMPROVEMENT_PLAN_20261212.md`（改进评估清单，待逐项决策）。
  - 重写 `ARCHITECTURE.md` 到 v40.3.7 实际结构。
  - 同步 `AGENTS.md`、`PROJECT_STRUCTURE.md`、`RELEASE_CHECKLIST.md`、
    `CONTRIBUTING.md` 头部；`STATUS.md` 与 `DEV_LOG.md` 各加一条。
- 本轮改动：已提交为 `docs:` 提交（HEAD 见 `git log -1`）；工作区无代码改动。
  涉及 `AGENTS.md`、`ARCHITECTURE.md`、`CONTRIBUTING.md`、`docs/AI_COLLABORATION.md`、
  `docs/current/{HANDOFF,IMPROVEMENT_PLAN_20261212,STATUS,DEV_LOG,PROJECT_STRUCTURE,RELEASE_CHECKLIST}.md`。
- 远端状态：`git log origin/main..HEAD` 为空即已同步；非空说明尚未推送。
- 未验证项：本轮只改文档，未跑代码回归、未改版本号、未构建安装包。
- 推送状态：2026-12-12 尝试推送失败（无法连接 `github.com:443`，超时）；
  提交仍在本地，待网络恢复后重试。
- 下一位注意：
  1. 先按 `docs/AI_COLLABORATION.md` §1 的顺序读，不要通读 CHANGELOG。
  2. 本机 `main` 相对发布线 ahead 103 / behind 27，**不要同步或互合并**；
     日常开发留在发布线或 `codex/<topic>` 任务分支。
  3. `IMPROVEMENT_PLAN_20261212.md` 是待评估清单，尚未实施；其中 NER 项与
     2026-12-10“不接入大模型或小模型”的用户决策冲突，默认搁置。
  4. 本轮文档改动已提交；开始代码任务前先确认远端是否同步（见上一条）。
