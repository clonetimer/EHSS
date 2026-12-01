#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/build-release"
PORT="${EHSS_WORKBENCH_PORT:-8765}"
command -v cmake >/dev/null 2>&1 || { echo "未找到 cmake，请先安装 CMake。" >&2; exit 1; }
PYTHON="$(command -v python3 || command -v python || true)"
[[ -n "$PYTHON" ]] || { echo "未找到 Python 3。" >&2; exit 1; }
echo "[EHSS] 配置 Release 构建..."
cmake -S "$ROOT" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release -DEHSS_BUILD_TESTS=ON
echo "[EHSS] 构建原生仿真内核..."
cmake --build "$BUILD" --parallel
[[ -x "$BUILD/ehss_tl_cli" && -x "$BUILD/ehss_dataset_cli" ]] || { echo "未找到 EHSS 仿真 CLI。" >&2; exit 1; }
URL="http://127.0.0.1:$PORT"
echo "[EHSS] 工作台地址：$URL"
if command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then open "$URL" >/dev/null 2>&1 || true; fi
exec "$PYTHON" "$ROOT/workbench/server.py" --build-dir "$BUILD" --host 127.0.0.1 --port "$PORT"
