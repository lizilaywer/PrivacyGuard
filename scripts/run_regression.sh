#!/bin/bash
# cp87(D3): 全量单元回归 —— 自动发现 tests/unit 下全部 test_*.py
# 用法: bash scripts/run_regression.sh
# 与快速菜单共用解释器选择和测试入口，透传编译、发现及测试失败的退出码。
set -euo pipefail
if (( $# )); then
    echo "用法：bash scripts/run_regression.sh" >&2
    exit 2
fi
exec bash "$(dirname -- "$0")/quick_start.sh" test
