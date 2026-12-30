# 安全回退

## 使用者

1. 退出软件。保留原件、已完成的导出和未完成的进度。记录当前版本、试用包文件名和 SHA-256。同一版本号可能有多个本地试用包。
2. 从[正式版本](https://github.com/lizilaywer/PrivacyGuard/releases)或已核对的本机归档取回对应平台的旧 ZIP，核对同名校验文件，解压到新的空目录。不要覆盖已有安装目录。不同版本可能共享本机配置。
3. 使用原件的副本，先试虚构样本，再重开导出件。旧版可能丢失原有黑框、保留底层图像或误删正文。回退程序不会修复旧导出件。高敏文件请重新处理并核对。

## 开发者

- 先核实分支、提交和现有修改。不要回写或清理未知工作，先在新目录比较。
- 优先从已验证的提交检出独立工作树。以下为仓库根目录的示例，使用前确认目标不存在且标签确为所需基准。

```text
git status -sb
git log -1 --oneline
git worktree add --detach ../PrivacyGuard-review-4046 v40.4.6
```

- 也可在新的空位置解压逐文件校验过的源码 ZIP。对早期提交使用 `git -c core.autocrlf=false archive` 保护 PDF 的字节偏移。源码包不含本机环境、用户设置和草稿。
- 按 [AGENTS](AGENTS.md#common-commands) 验证完整回归及受影响的专项。需要撤回已共享的改动时，核实依赖关系，在单独分支生成明确的反向提交并复验，保留共享历史。
- 历史检查点见 [rollback_journal.md](rollback_journal.md)。`restore_checkpoint.sh` 属于早期 Word 迭代，可能覆盖同名文件。不要在现用工作区直接恢复，不要复制快照内的私人配置。旧记录 `20260302_word_batch_replace_cp0` 至 cp4 只用于追溯。
