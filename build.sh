#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

# Use the resolver verified against the tagged cross-platform lockfile.
npm exec --yes --package=npm@11.6.1 -- bash -e <<'FRONTEND_BUILD'
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run verify:frontend-dist
FRONTEND_BUILD
uv build --wheel "$@"
