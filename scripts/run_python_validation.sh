#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then
  echo "Usage: $0 /path/to/ehss_python_v0_1" >&2
  exit 2
fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/build-linux"
python3 "$ROOT/python/validate_against_python.py" \
  --library "$BUILD/libehss.so" \
  --cli "$BUILD/ehss_cli" \
  --python-source "$1" \
  --output "$ROOT/results/python_cpp_validation.json"
