#!/usr/bin/env bash
# this_file: build.sh
# Build the fourteen pure-Python distributions that are released on PyPI.
set -euo pipefail
cd "$(dirname "$0")"
# A new package first needs a PyPI project with a trusted publisher, and a higher count in release.yml.
RELEASED=(
  mcruft mcruft-deckcraft mcruft-designcraft mcruft-pdfcraft mcruft-photocraft mcruft-vectorcraft
  mcruft-wordcraft mcruft-gridcraft mcruft-figcraft mcruft-cadcraft mcruft-lightcraft mcruft-filmcraft
  mcruft-effectcraft mcruft-soundcraft
)
case "${1:-}" in
  --help|-h) echo 'Usage: ./build.sh [--dry-run] (replaces dist/; fourteen Python wheel/sdist pairs)'; exit 0 ;;
  --dry-run) echo "Would replace dist/ and run: uv build --package NAME -o dist for: ${RELEASED[*]}"; exit 0 ;;
esac
[[ $# == 0 ]] || { echo 'Usage: ./build.sh [--dry-run]' >&2; exit 1; }
rm -rf dist
for name in "${RELEASED[@]}"; do
    uv build --package "$name" -o dist
done
ls -lh dist
