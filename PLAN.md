---
this_file: PLAN.md
---

# mcruft plan

Source brief: `../issues/101.md`. Agent rules: `AGENTS.md`. Binding design: `SPEC.md`.

One sentence: a unified Python API for paged 2D documents (and embedded media) that
routes operations to ArtCraft engines (Rust bindings, CLIs, MCP servers) and native
Python/Rust format libraries, stored in a `.mcruft` package folder.

The MVP is released; its history is in `CHANGELOG.md`. This file holds remaining work only.

## Constraints

- The API models Document → Page → Frame plus media. Products are engines picked by
  capability, never the API structure.
- Every conversion offers `editable` and `fidelity`, and reports its losses.
- `.mcruft` references native assets; it never re-encodes them into an internal format.
- Native bindings link engine crates pinned to commit SHAs, never UI, MCP, CLI, updater or
  network crates. Wheels never download anything at runtime.
- `../vendors/` is reference only: no path imports or path dependencies.

## 1. Publish the new adapters

- Register a trusted publisher on PyPI for `mcruft-{wordcraft,gridcraft,figcraft,cadcraft,lightcraft,
  filmcraft,effectcraft,soundcraft}`: repository `twardoch/mcruft`, workflow `release.yml`,
  environment `pypi`. Only the PyPI account owner can do this.
- Then add them to `RELEASED` in `build.sh`, raise the file count in `release.yml`, and add them to the
  `engines` and `all` extras.
  Check: `./build.sh` writes 14 wheels and 14 sdists; `mcruft[engines]` installs from PyPI.

## 2. Refresh the bundled CLIs

- The `-bin` wheels carry CLIs from 0.10 to 0.16, while 0.20 to 0.26 are current. Rebuilding them
  redistributes new binaries, so check each product's licence files first.
  Check: the adapter suites pass with `MCRUFT_<PRODUCT>_CLI` pointing into each new wheel.

## 3. Frame write-back

- Place edited content other than text back into the original asset (SPEC §7).
  Check: an image edited in PhotoCraft replaces the picture on its slide and keeps its box.
