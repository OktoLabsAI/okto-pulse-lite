#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
output="${1:-./dist}"
if command -v cygpath >/dev/null 2>&1; then
    output="$(cygpath -am "$output")"
elif [[ "$output" != /* ]]; then
    output="$(pwd)/$output"
fi

exec bash "$root/build.sh" --out-dir "$output"
