---
this_file: src_docs/md/development/index.md
---

# Development and releases

Clone [twardoch/mcruft](https://github.com/twardoch/mcruft), then:

```bash
uv sync --locked --all-packages --all-extras
source lib/guard.sh && run_gates
./build.sh
```

`run_gates` checks lint, formatting, strict types and the tests, which must cover every line
and branch. Product tests use real CLIs when available and write into temporary directories;
the same adapters are also tested against a fake CLI, so the gates pass without any.
The core build makes fourteen wheels and fourteen sdists. Native and binary artifacts are separate;
they are not rebuilt by the Linux release workflow.

## Documentation

Authored Markdown lives in `src_docs/md`; `src_docs/mkdocs.yml` configures ProperDocs and
MaterialX. The compiled dependency set is `src_docs/requirements.txt`.

```bash
uv venv .cache/docs
uv pip install --python .cache/docs/bin/python -r src_docs/requirements.txt
.cache/docs/bin/properdocs build --strict -f src_docs/mkdocs.yml
.cache/docs/bin/properdocs serve -f src_docs/mkdocs.yml
```

The strict build writes static output to `docs/`. Every push to main runs the documentation
workflow, commits that generated folder, and deploys the same output to GitHub Pages.
Pull requests build without publishing. Generated output is not the editing source.

## Releases

The fourteen pure-Python packages derive their version from Git tags through hatch-vcs.
`./release.sh [patch|minor|major]` runs the gates, stamps the changelog and uses gitnextver to commit,
tag and push. `./publish.sh [vX.Y.Z]` dispatches the release workflow, which creates the tag.
Use one or the other: a pushed tag already publishes. Either tag runs `.github/workflows/release.yml`: gates, build, GitHub release, then PyPI
through trusted publishing (OIDC, no token).

The `-bin` and native wheels are built locally (macOS arm64). `./publish-binary.sh <package> [version]` builds one, attaches it to a draft GitHub release and dispatches
`.github/workflows/binaries.yml`, which uploads it to PyPI and deletes the draft. Drafts
create no Git tag, so hatch-vcs versions stay clean.

To release all twelve distributions, prepare the five licensed CLI bundles using
`tools/bundle_cli.py --version 1.0.0`, and build the native binding with maturin on macOS
arm64. Package versions can differ from the embedded upstream CLI version, recorded in
NOTICE. Preserve upstream licence files with `--license-dir`. Inspect metadata, hashes
and an isolated install before publication. Never overwrite a published version's bytes.

If an upload is interrupted, run `./publish.sh vX.Y.Z` again with the same tag. The workflow
reuses the files of the existing GitHub release and skips those PyPI already has.

Register every distribution on its PyPI Publishing page (new projects use
[account publishing](https://pypi.org/manage/account/publishing/)). Owner `twardoch`,
repository `mcruft`, environment `pypi`: use workflow `release.yml` for the six
core/adapter packages and `binaries.yml` for the five `-bin` packages and
`mcruft-pdfcraft-native`. Workflow filenames and environment must match exactly.
Account-side registrations require an authenticated PyPI session; workflow code alone
does not register them. An authenticated audit on 2026-11-18 verified all twelve
active publishers match these repository, workflow and environment fields.
No registration changes were needed. All four lifecycle scripts support `--help`
and `--dry-run`.

See [agent workflow](../workflow.md) and the repository's `AGENTS.md` for contribution rules.
