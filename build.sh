#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run verify:frontend-dist
uv build --wheel "$@"
