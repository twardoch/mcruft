#!/usr/bin/env bash
# this_file: lib/guard.sh
# Share clean-tree, version and quality checks, and changelog release notes.
set -euo pipefail

require_clean() {
    local status
    status=$(git status --porcelain)
    if [[ -n "$status" ]]; then
        printf 'Working tree must be clean:\n%s\n' "$status" >&2
        return 1
    fi
}

require_tagged_head() {
    local tag
    while IFS= read -r tag; do
        if [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
            printf '%s\n' "$tag"
            return 0
        fi
    done < <(git tag --points-at HEAD --sort=-version:refname)
    echo 'HEAD must be exactly at a vMAJOR.MINOR.PATCH tag.' >&2
    return 1
}

run_gates() {
    # `uv run` refreshes only the root package; sync all packages so their metadata matches Git.
    uv sync --locked --all-packages --all-extras --quiet &&
        uv run ruff check . && uv run ruff format --check . &&
        uv run mypy && uv run pytest -q --cov
}

# Print the CHANGELOG section of a tag; empty when it has none.
release_notes() {
    awk -v tag="$1" '
        index($0, "## " tag " (") == 1 { found=1; next }
        found && /^## / { exit }
        found { print }
    ' CHANGELOG.md
}

verify_dist_version() {
    uv run python - "${1#v}" dist/* <<'PY'
import sys
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

expected, *files = sys.argv[1:]
for filename in files:
    path = Path(filename)
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            name, = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            metadata = archive.read(name)
    else:
        with tarfile.open(path) as archive:
            name, = [n for n in archive.getnames() if n.count("/") == 1 and n.endswith("/PKG-INFO")]
            metadata = archive.extractfile(name).read()
    version = BytesParser().parsebytes(metadata)["Version"]
    if version != expected:
        sys.exit(f"{path}: version {version!r} does not match {expected!r}")
print(f"Verified {len(files)} distributions at {expected}")
PY
}

# Print one command that finishes a release whose push failed. It stops if the tag did arrive, and
# at the first failing step: pushing a tag publishes, so a conflicted rebase must never be tagged.
push_retry() {
    local branch
    branch=$(git branch --show-current)
    echo "git ls-remote --exit-code origin refs/tags/$1 || { git pull --rebase origin $branch \\"
    echo "  && git tag --force --annotate $1 --message $1 \\"
    echo "  && git push --atomic origin HEAD:refs/heads/$branch refs/tags/$1; }"
}
