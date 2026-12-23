#!/usr/bin/env bash
# this_file: publish-binary.sh
#
# Publish one binary wheel to PyPI without a token:
#   ./publish-binary.sh mcruft-deckcraft-bin 1.0.1     # bundles the latest DeckCraft release
#   CLI_VERSION=0.20.0 ./publish-binary.sh mcruft-deckcraft-bin 1.0.1   # or this one
#   BUILD_ONLY=dist ./publish-binary.sh mcruft-deckcraft-bin 1.0.1      # build into dist/, no upload
#   ./publish-binary.sh mcruft-pdfcraft-native         # version from native/.../pyproject.toml
# Builds the macOS arm64 wheel here, attaches it to a draft GitHub release (no git tag),
# then dispatches .github/workflows/binaries.yml, which uploads it through Trusted
# Publishing and deletes the draft. The six pure packages use ./publish.sh instead.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

PKG="${1:?usage: $0 mcruft-<product>-bin VERSION | mcruft-pdfcraft-native}"
VER="${2:-}"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK:?}"' EXIT
OUT="${BUILD_ONLY:-$WORK/wheel}"

# Download a product's signed CLI and every licence notice. The release zip lacks some notices of
# libraries inside the binary, so the ones at the source tag are added.
fetch_cli() {
  local product="$1" upstream="storytold/$1" tag
  tag="${CLI_VERSION:+v$CLI_VERSION}"
  tag="${tag:-$(gh release view -R "$upstream" --json tagName -q .tagName)}"
  gh release download "$tag" -R "$upstream" -p "$product-cli-${tag#v}-macos-universal.zip" -D "$WORK"
  unzip -q "$WORK/$product-cli-${tag#v}-macos-universal.zip" -d "$WORK/unzipped"
  mkdir "$WORK/licenses"
  mv "$WORK/unzipped/$product-cli-${tag#v}-macos-universal" "$WORK/licenses/release"
  mv "$WORK/licenses/release/$product-cli" "$WORK/"
  codesign --verify --strict "$WORK/$product-cli"
  git -c advice.detachedHead=false clone -q --depth 1 --branch "$tag" --filter=blob:none --sparse \
    "https://github.com/$upstream" "$WORK/source"
  git -C "$WORK/source" sparse-checkout add licenses
  mkdir "$WORK/licenses/source"
  (cd "$WORK/source" && cp -R LICENSE* NOTICE* licenses "$WORK/licenses/source/")
  find "$WORK/source" -maxdepth 1 -name 'ATTRIBUTION*' -exec cp {} "$WORK/licenses/source/" \;
}

case "$PKG" in
  mcruft-pdfcraft-native)
    manifest=native/mcruft_pdfcraft_native
    pinned="$(sed -n 's/^version = "\(.*\)"/\1/p' "$manifest/pyproject.toml" | head -n1)"
    if [[ -n "$VER" && "$VER" != "$pinned" ]]; then
      echo "error: $manifest/pyproject.toml pins $pinned; edit it to release $VER" >&2
      exit 1
    fi
    VER="$pinned"
    uvx maturin build --release -m "$manifest/Cargo.toml" -o "$OUT"
    ;;
  mcruft-*-bin)
    product="${PKG#mcruft-}"; product="${product%-bin}"
    [[ -n "$VER" ]] || { echo "error: give the version for $PKG" >&2; exit 1; }
    fetch_cli "$product"
    uv run python tools/bundle_cli.py "$product" --out "$OUT" --version "$VER" \
      --binary "$WORK/$product-cli" --license-dir "$WORK/licenses"
    ;;
  *)
    echo "error: unknown binary package '$PKG'" >&2
    exit 1
    ;;
esac

if [[ ! "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "error: '$VER' is not MAJOR.MINOR.PATCH" >&2
  exit 1
fi
RELEASE="$PKG-v$VER"
ls -lh "$OUT"/"${PKG//-/_}-$VER"-*.whl
if [[ -n "${BUILD_ONLY:-}" ]]; then exit 0; fi

REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"

gh release create "$RELEASE" "$OUT"/*.whl -R "$REPO" --draft --title "$RELEASE" \
  --notes "Staging for PyPI; deleted by binaries.yml after upload."
gh workflow run binaries.yml -R "$REPO" -f release="$RELEASE"
sleep 5
gh run list -R "$REPO" --workflow binaries.yml -L 1
echo "Follow it with: gh run watch -R $REPO"
