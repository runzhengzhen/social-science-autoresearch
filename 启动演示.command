#!/bin/zsh
set -eu
TASK_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$TASK_ROOT"
TASK_PY=""
for candidate in "$TASK_ROOT/.venv/bin/python" python3.13 python3.12 python3.11 python3.10 /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3,10))'; then
    TASK_PY="$candidate"
    break
  fi
done
if [[ -z "$TASK_PY" ]]; then
  echo '需要 Python 3.10 或更新版本。请先安装后重试。'
  exit 1
fi
export PYTHONPATH="$TASK_ROOT/src"
mkdir -p "$TASK_ROOT/runs"
TASK_RUN="$(mktemp -d "$TASK_ROOT/runs/synthetic-demo-XXXXXX")"
echo '正在使用随项目提供的纯合成材料验证研究流程。'
"$TASK_PY" -m ssresearch run --spec examples/demo/spec.json --work "$TASK_RUN"
"$TASK_PY" -m ssresearch review --spec examples/demo/spec.json --work "$TASK_RUN" --reviewer synthetic-demo-only
"$TASK_PY" -m ssresearch run --spec examples/demo/spec.json --work "$TASK_RUN"
"$TASK_PY" -m ssresearch export --spec examples/demo/spec.json --work "$TASK_RUN"
echo "工作草稿与验证摘要已保存到：$TASK_RUN"
