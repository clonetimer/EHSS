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
"$PYTHON" "$ROOT/workbench/server.py" --build-dir "$BUILD" --host 127.0.0.1 --port "$PORT" &
SERVER_PID=$!
cleanup() { kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
READY=0
for _ in $(seq 1 40); do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then echo "EHSS 工作台服务提前退出，请检查端口 $PORT 是否被占用。" >&2; exit 1; fi
  if "$PYTHON" -c 'import sys,urllib.request; sys.exit(0 if urllib.request.urlopen(sys.argv[1],timeout=1).status == 200 else 1)' "$URL/api/capabilities" >/dev/null 2>&1; then READY=1; break; fi
  sleep 0.5
done
[[ "$READY" -eq 1 ]] || { echo "EHSS 工作台服务启动超时。" >&2; exit 1; }
echo "[EHSS] 工作台已就绪：$URL"
if command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then open "$URL" >/dev/null 2>&1 || true; fi
wait "$SERVER_PID"
