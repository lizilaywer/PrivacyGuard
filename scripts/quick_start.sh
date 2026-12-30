#!/usr/bin/env bash
# PrivacyGuard 快速启动脚本。仅显式选择启动、测试或打包时运行相应的本地程序。
set -euo pipefail
cd -- "$(dirname -- "$0")/.."

python_path() {
    if [[ -n ${PRIVACYGUARD_PYTHON:-} ]]; then
        printf '%s\n' "$PRIVACYGUARD_PYTHON"
        return
    fi
    case "$OSTYPE" in
        darwin*)  if [[ -x venv_macos_release/bin/python3 ]]; then
                      echo venv_macos_release/bin/python3
                  else
                      echo venvmac/bin/python3
                  fi ;;
        msys*|cygwin*) echo venv_win/Scripts/python.exe ;;
        *) command -v python3 ;;
    esac
}

run_python() {
    local py
    py=$(python_path) || { echo "找不到 python3" >&2; return 1; }
    if [[ ! -x "$py" || -d "$py" ]]; then
        echo "请先核对本机解释器 $py，参见 AGENTS.md" >&2
        return 1
    fi
    "$py" "$@"
}

usage() {
    cat <<'HELP'
PrivacyGuard  |  bash scripts/quick_start.sh [命令]
  1  start     启动应用             2  test       运行回归
  3  build     构建本机便携包       5  log        查看开发日志
  6  status    查看当前状态         7  version    查看版本
  8  git       查看分支与改动      10  progress   查看项目进度
 12  exit      退出
提交、创建分支及依赖调整请按 AGENTS.md 和 docs/AI_COLLABORATION.md 单独处理。
HELP
}

dispatch() {
    case "$1" in
        1|start|run) run_python main.py ;;
        2|test)
            if [[ ! -f main.py || ! -d privacyguard ]] || ! compgen -G 'tests/unit/test_*.py' >/dev/null; then
                echo "缺少应用源码或单元测试，回归未执行" >&2
                return 1
            fi
            run_python -m compileall -q main.py theme.py privacyguard tests
            QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu \
                run_python -m unittest discover -s tests/unit -t . -p 'test_*.py' -v ;;
        3|build)
            case "$OSTYPE" in
                darwin*) bash packaging/macos/scripts/build_portable.sh ;;
                msys*|cygwin*) run_python packaging/windows/scripts/build_portable.py ;;
                *) echo "请在 Windows 或 macOS 本机打包" >&2; return 2 ;;
            esac ;;
        5|log) head -n 20 docs/current/DEV_LOG.md ;;
        6|status) head -n 10 docs/current/STATUS.md ;;
        7|version) grep -q '[^[:space:]]' version.txt || { echo "缺少版本号" >&2; return 1; }
                   cat version.txt ;;
        8|git) git --no-optional-locks status -sb
               git log -1 --oneline ;;
        10|progress) PYTHONIOENCODING=${PYTHONIOENCODING:-utf-8} run_python scripts/check_progress.py ;;
        12|exit) exit 0 ;;
        help|-h|--help) usage ;;
        *) usage >&2; return 2 ;;
    esac
}

if (( $# > 1 )); then
    usage >&2
    exit 2
elif (( $# == 1 )); then
    dispatch "$1"
elif [[ -t 0 ]]; then
    while true; do
        usage
        read -r -p "请选择操作 " choice || break
        dispatch "$choice"
    done
else
    usage
fi
