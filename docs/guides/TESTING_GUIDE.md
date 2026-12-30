# PrivacyGuard 测试指南

开发入口见 [AGENTS.md](../../AGENTS.md)，分工、文件位置及交接见[协作规程](../AI_COLLABORATION.md)。比较前确认 `version.txt`、分支和提交。试用分支可能和正式版显示相同的版本号。

## 1. 判定基线

从[交接现场](../current/HANDOFF.md)找到当前待测版本及对应的[实测记录](../current/DEV_LOG.md)。对照相同平台、依赖、样本和测试入口的结果。每次记录总数、通过、失败、错误、跳过的原因及未测范围。新增跳过和总数下降都需要逐条解释。

`tests/unit/test_*.py` 由标准库 `unittest` 自动发现。`tests/legacy/` 仅供历史追溯。`tests/integration/` 中的导航和水印桌面测试有单测启动的子进程，单独复跑时不与发现总数相加。

## 2. 本机执行

在项目根目录运行。先测改动对应的模块，再执行完整回归。以下用已有黑框保护举例。

**Windows PowerShell**

```powershell
.\venv_win\Scripts\python.exe -m unittest tests.unit.test_pdf_source_covers -v
powershell -ExecutionPolicy Bypass -File scripts/run_regression.ps1
```

**macOS**

```bash
./venv_macos_release/bin/python3 -m unittest tests.unit.test_pdf_source_covers -v
bash scripts/run_regression.sh
```

回归脚本负责编译和发现测试。确认解释器及退出码，查看失败的模块。Windows 摘要只显示关键行，定位失败可用对应解释器单独运行该模块并加 `-v`。macOS 优先使用 `venv_macos_release`，旧环境 `venvmac` 只用于本地开发回退。打包必须满足[当前平台要求](../packaging/README.md)。

以下 `python` 指上述项目解释器。架构检查先检查工作树源码，`--tracked` 还检查 Git 索引路径。没有 Git 元数据的源码包先去掉这个参数。暂存后复查文件内容，确认未夹带隐私信息。

```text
python scripts/check_architecture.py --tracked
python scripts/license_headers.py check
python -m ruff check main.py privacyguard tests
python main.py --self-test
```

## 3. 按风险选测试

| 改动 | 可从这些单测入手 | 人工或集成复查 |
| --- | --- | --- |
| PDF 遮罩、批注与原文 | `test_pdf_source_covers`、`test_pdf_hidden_layers`、`test_vector_guard` | 覆盖旧黑框、笔迹、矢量章、表单和替代文字。分别核对底层可提取信息、遮罩像素和邻字。 |
| 水印检测与去除 | `test_watermark`、`test_watermark_tables`、`test_watermark_tiles` | 自动、手动两种入口。保留同名正文与表格斜字，检查页外副本、撤销和重做。 |
| OCR、定位与换行 | `test_mixed_pdf_ocr`、`test_wrap_review`、`test_oriented_export` | 文字页、扫描页和混合页，旋转、歪斜、压缩和低对比。框选与设置关键词应覆盖相同字，分段替换只写一次。 |
| 工作副本与导出 | `test_export_transaction`、`test_document_export_flow`、`test_undo_redo` | 逐项选择保持版式、清理隐藏信息和纯图导出。校验另存、取消、占用、密码、草稿与原件保护。 |
| Word 与批量替换 | `test_word_parts`、`test_word_preview_load`、`test_batch_word_replace` | 对照原文、双栏预览和独立阅读器中的成品，含表格、页眉、页脚、软换行和超链接。 |
| 启动、界面与配置 | `test_configuration_recovery`、`test_toolbar_layout`、`test_worker_lifecycle` | 首次启动、旧配置升级、取消、关窗、重复切换模式及不同窗口宽度。 |

安全相关验证先造一个能复现旧问题的样本，再放一个相近但必须保留的对照。导出后关闭并重开成品，核对处理前后原件的内容摘要。记录性能时注明设备、页数、样本类型、冷启动或重复运行、测量次数，分别看打开、识别和保存时间。

## 4. 新增测试

- 新用例放入 `tests/unit/test_<主题>.py`，继承 `unittest.TestCase`，用 `test_` 开头命名方法。新文件须保留统一版权头。测试临时产物使用 `TemporaryDirectory`，关闭文件、PDF 文档和临时窗口后再回收目录。
- 合成样本应覆盖两个方向的断言。真实材料只能在授权的本地环境按需复验，使用副本，不提交原件、路径、截图或输出。不依赖私有配置、私人关键词、网络或已有草稿。
- 仅在确实缺少可选样本或系统能力时说明原因并跳过对应项。导入错误、断言失败或工作线程异常应使测试失败。新逻辑和原场景保留独立回归。
- Qt 测试在导入控件前设置离屏平台，复用并持有 `QApplication` 实例。只有同步算法验证才直接调用 `run()`。跨线程信号、取消、资源释放需另测事件循环和线程结束，工作台文档仍归同一个线程。

```python
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication

_APP = QApplication.instance() or QApplication(["pg-tests"])
```

## 5. 持续集成与打包

以 [CI 配置](../../.github/workflows/ci.yml) 为准。向 `main`、`codex/**` 推送、提交以 `main` 为目标的 PR 或手工触发时，在 Windows 和 macOS 验证。常规检查与便携构建是不同步骤。手工触发，或符合工作流条件且提交说明以 `verify-portable:`、`release:` 开头的推送会增加便携构建。构建通过后仍需按[发布检查表](../current/RELEASE_CHECKLIST.md)核对授权、提交、归档与解压自检。

失败时保留最小复现、退出码和经去敏的摘要，按[安全反馈流程](../../SECURITY.md)报告。涉及真实材料时不要在共享对话或公开 Issue 中粘贴日志原文。
