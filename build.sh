#!/usr/bin/env bash
# this_file: build.sh
# Build the six pure-Python distributions that are released on PyPI.
set -euo pipefail
cd "$(dirname "$0")"
# Other workspace packages wait for a PyPI project with a trusted publisher. Adding one here also
# means raising the file count in release.yml.
RELEASED=(mcruft mcruft-deckcraft mcruft-designcraft mcruft-pdfcraft mcruft-photocraft mcruft-vectorcraft)
case "${1:-}" in
  --help|-h) echo 'Usage: ./build.sh [--dry-run] (replaces dist/; six Python wheel/sdist pairs)'; exit 0 ;;
  --dry-run) echo "Would replace dist/ and run: uv build --package NAME -o dist for: ${RELEASED[*]}"; exit 0 ;;
esac
[[ $# == 0 ]] || { echo 'Usage: ./build.sh [--dry-run]' >&2; exit 1; }
rm -rf dist
for name in "${RELEASED[@]}"; do
    uv build --package "$name" -o dist
done
ls -lh dist
