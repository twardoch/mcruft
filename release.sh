#!/usr/bin/env bash
# this_file: release.sh
# Gate, stamp the changelog and push a version tag through gitnextver.
# The tag triggers .github/workflows/release.yml, the only builder: it creates the GitHub
# release and publishes the same files to PyPI.
set -euo pipefail
cd "$(dirname "$0")"
source lib/guard.sh
case "${1:-}" in
  --help|-h) echo 'Usage: ./release.sh [patch|minor|major] [--dry-run] (commits, tags and pushes)'; exit 0 ;;
  --dry-run) echo 'Would gate, stamp CHANGELOG, and run gitnextver (commit/tag/push); release.yml then builds and publishes.'; exit 0 ;;
esac
BUMP=${1:-patch}
if [[ "${2:-}" == --dry-run && $# == 2 ]]; then
    [[ "$BUMP" =~ ^(patch|minor|major)$ ]] || { echo 'Expected patch, minor or major' >&2; exit 1; }
    echo "Would release the next $BUMP version: gates, gitnextver commit/tag/push; release.yml then builds and publishes."
    exit 0
fi
if [[ $# -gt 1 || ! "$BUMP" =~ ^(patch|minor|major)$ ]]; then
    echo 'Usage: ./release.sh [patch|minor|major]' >&2
    exit 1
fi
require_clean
run_gates
git fetch --tags --quiet
NEXT=$(git tag | uvx --from gitnextver python -c '
import sys
from gitnextver.versioning import next_version
print(next_version(sys.stdin.read().splitlines(), bump=sys.argv[1], initial="v0.1.0"))
' "$BUMP")
uv run python - "$NEXT" <<'PY'
import re
import sys
from datetime import date
from pathlib import Path

path = Path("CHANGELOG.md")
text, count = re.subn(
    r"^## Unreleased[ \t]*$",
    f"## Unreleased\n\n## {sys.argv[1]} ({date.today().isoformat()})",
    path.read_text(), count=1, flags=re.MULTILINE,
)
if not count:
    sys.exit("CHANGELOG.md must contain a ## Unreleased heading")
path.write_text(text)
PY
if ! TAG=$(uvx gitnextver --bump "$BUMP"); then
    if git rev-parse --verify --quiet "refs/tags/$NEXT" >/dev/null; then
        # Already committed and tagged: running this script again would skip a version.
        echo "$NEXT is tagged locally but not confirmed on origin. Do not rerun release.sh; retry the push:" >&2
        echo "  git push --atomic origin HEAD:refs/heads/$(git branch --show-current) refs/tags/$NEXT" >&2
    else
        git checkout -- CHANGELOG.md
    fi
    exit 1
fi
if [[ "$TAG" != "$NEXT" ]]; then
    printf 'gitnextver returned %s; expected %s\n' "$TAG" "$NEXT" >&2
    exit 1
fi
require_clean
HEAD_TAG=$(require_tagged_head)
[[ "$HEAD_TAG" == "$TAG" ]]
echo "Pushed $TAG; release.yml builds and publishes it. Follow it with: gh run watch"
