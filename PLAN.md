---
this_file: PLAN.md
---

# mcruft MVP plan

Source brief: `../issues/101.md`. Agent rules: `AGENTS.md`.

One sentence: a unified Python API for paged 2D documents (and embedded media) that
routes operations to ArtCraft engines (Rust bindings, CLIs, MCP servers) and native
Python/Rust format libraries, stored in a `.mcruft` package folder.

## Global Constraints

- Packages: metapackage `mcruft`; per-product `mcruft_vectorcraft`, `mcruft_deckcraft`,
  `mcruft_photocraft`, `mcruft_pdfcraft`, `mcruft_designcraft`. Python >= 3.12, uv
  workspace, hatch-vcs versioning.
- The top-level API models Document → Page → Frame (text, vector, image, media) plus
  embedded media. Products are engines picked by capability, never the API structure.
- Every conversion offers two policies: `editable` (keep structure, may lose fidelity)
  and `fidelity` (keep appearance, may lose editability). Losses are reported, not hidden.
- `.mcruft` is a folder package: a manifest (JSON) + native asset files (ArtCraft native
  or reference formats such as .pdf/.pptx/.svg/.psd/.idml) + optional single-page PDF
  previews. Assets are referenced, not re-encoded into an internal format.
- Engines: CLI (`<app>-cli run`/`commands`), MCP (`<app>-cli mcp`, stdio), native
  bindings (PyO3/maturin over engine crates pinned to commit SHAs; never UI/MCP/CLI/
  updater/network crates). CLI flags differ per app; verify per app.
- Bundled wheels: each product's wheel is a separate package; no runtime downloads.
- Vendors under `../vendors/` are reference only; never path-import them.
- Don't over-engineer, over-test, over-document. Batch-2 products are out of scope.

## Tasks

### Task 1: Product research

Write `src_docs/md/research/products/<app>.md` for vectorcraft, deckcraft, photocraft, pdfcraft,
designcraft, plus `src_docs/md/research/products/README.md` (comparison matrix). For each:
read/write formats; CLI subcommands and flags (from `<app>-cli --help` and
`<app>-cli commands`); MCP tools (from source / `tools/list`); Rust crates that are
bindable (engine/format/model/render/pdf) vs not (ui, mcp, automation); key command ids
for open/save/export/page ops; native file format; gaps vs the reference product.
Also summarise lessons from `../vendors/pydoccraft`, `../vendors/craft-suite-api`,
`../vendors/artcraft-in-a-box` in `src_docs/md/research/vendors.md`.

### Task 2: Native-format library research

Write `src_docs/md/research/native-libs.md`: candidates for pdf, svg, psd, pptx, docx, xlsx
(Rust with Python bindings preferred, then pure Python). Per lib: license, maintenance
(last release, stars), Python wheels, bundled native deps, read/write capabilities. End
with a selection table for the MVP and rationale.

### Task 3: Spec

Write `SPEC.md`: object model (Document, Page, Frame kinds, Media, Asset), `.mcruft`
package layout + manifest JSON schema, engine/capability registry and routing, conversion
matrix with editable vs fidelity policies, operations list (split/merge pages, export
pdf embedded-fonts/outlined-fonts/png/svg, import pdf/images as pages, frame round-trip to
a specialist engine, video keyframes ↔ slides), package layout of the repo and wheels.
Based on Tasks 1–2.

### Task 4: Agent framework

Update `AGENTS.md` and write `src_docs/md/workflow.md`: how work is delegated (codex relay,
claude subagents, max two concurrent), review gates, test commands, release steps.

### Task 5: Scaffold

Per SPEC.md §3, §4, §6 and §9, set up a uv workspace with these parts:

- `packages/mcruft`:
  - the model
  - `.mcruft` package I/O following the §3 rules
  - Report, Loss and the errors
  - a router with entry-point discovery
  - a CLI runner
  - a lib engine covering the §4 inspect table
  - an MCP session under the `[mcp]` extra
- `packages/mcruft_<product>` ×5: engine declarations (binary lookup, version, the capabilities from §5). Adapters may be stubs that raise `UnsupportedRoute` until Task 6.
- `native/mcruft_pdfcraft_native`: a maturin skeleton, kept outside the workspace.
- `tools/bundle_cli.py`: builds the arm64 `mcruft-<product>-bin` wheel.

Gates: `uv run ruff check .` and `uv run pytest -q`.

### Task 6: MVP operations

Implement the SPEC §5 routes and the §5.2 export pipeline end to end:

- open/inspect for pdf, pptx, svg and png
- `add_file`
- manifest-level split/merge
- save/load with previews
- export to pdf, png, svg and pptx under both policies
- convert pptx→pdf and pdf→svg under both policies
- the outline pass
- page-level `edit_in`

Tests run against the real CLIs, are skipped when a binary is missing, and write only under `tmp_path`.

### Task 7: Publish

Quality gate (slop clean, verification, code review), README/CHANGELOG, push to GitHub.

#### Publication recovery (done 2026-11-04)

All six projects have verified `0.1.2` wheels and sdists on PyPI (steps 1–3 done;
see `src_docs/md/handoffs/pypi-0.1.2-status-20261104.json`). Step 4 completed 2026-11-07:
all five CLI bundles and native binding are published; core/engines 0.1.3 exposes
the `all` extras. All eighteen new-release files are hash-verified, and an isolated
PyPI-only `mcruft[all]==0.1.3` install passed on macOS arm64. Evidence is in
`src_docs/md/handoffs/pypi-0.1.3-status-20261107.json`, `pypi-binary-status-20261107.json`
and `pypi-all-install-20261107.json` in that directory. `TODO.md` is complete.

1. Preview `tools/resume_publish.py --dist .cache/publish-resume-0.1.2` and
   compare the preserved artifact hashes with `src_docs/md/handoffs/pypi-0.1.2-artifacts.json`.
1. With credentials loaded privately, make one `--publish` attempt. Respect 429
   and any server retry deadline; never bump versions or change identities for quota.
1. Verify all twelve files against PyPI hashes, then perform an isolated registry
   install of `mcruft[engines]==0.1.2` from outside the source workspace.
1. Treat the root-install and `all`-extra changes as a separate future stable release:
   audit current edits, complete binary licences and platform checks, publish all
   native/binary dependencies, and verify `mcruft[all]` in an isolated environment.

## Documentation and v1.0.0 release (2026-11-07)

Preserve the original docs under src_docs/md. Add a complete user-facing guide, API,
package/route reference and explanations. Configure locked ProperDocs/MaterialX builds
into docs on every main push and deploy Pages. Give all twelve PyPI distributions
readable Markdown descriptions and URLs. Release all twelve at 1.0.0, retaining upstream
CLI version provenance and licences. Verify archive metadata, published hashes, isolated
installation, native/CLI runtime behavior and live desktop/mobile navigation/search.

Completed: all twelve distributions released as v1.0.0, all 18 artifact hashes
verified, registry-only full installation and live site verification passed.
See WORK.md and src_docs/md/handoffs/v1.0.0-completion-audit.json.
