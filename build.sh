#!/usr/bin/env bash
# this_file: build.sh
# Build the six pure-Python workspace distributions.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  --help|-h) echo 'Usage: ./build.sh [--dry-run] (replaces dist/; six Python wheel/sdist pairs)'; exit 0 ;;
  --dry-run) echo 'Would replace dist/ and run: uv build --all-packages -o dist'; exit 0 ;;
esac
[[ $# == 0 ]] || { echo 'Usage: ./build.sh [--dry-run]' >&2; exit 1; }
rm -rf dist
uv build --all-packages -o dist
ls -lh dist
