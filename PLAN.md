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

- Release mcruft first: the adapters need a version newer than 1.0.4.
- Upload `mcruft-{wordcraft,gridcraft,figcraft,cadcraft,lightcraft,filmcraft,effectcraft,soundcraft}` once
  with a temporary PyPI API token, which creates the projects. Pending trusted publishers do not work
  here: PyPI accepts only one per repository, workflow and environment, and three per account.
- Give each new project a trusted publisher (repository `twardoch/mcruft`, workflow `release.yml`,
  environment `pypi`) and delete the token. Only the PyPI account owner can do these steps.
- Then add them to `RELEASED` in `build.sh`, raise the file count in `release.yml`, and add them to the
  `engines` and `all` extras.
  Check: `./build.sh` writes 14 wheels and 14 sdists; `mcruft[engines]` installs from PyPI.

## 2. Publish the refreshed bundled CLIs

- The `-bin` wheels on PyPI carry CLIs from 0.10 to 0.16; 0.20 to 0.27 are current. Wheels with the
  current ones build with `BUILD_ONLY=dist ./publish-binary.sh mcruft-<product>-bin 1.0.1` and pass the
  adapter suites. All five products are MIT OR Apache-2.0 and may be redistributed with their notices;
  PdfCraft's text recognition models are CC-BY-SA-4.0 and need the bundled attribution.
- Publishing cannot be undone, so the maintainer runs the same command without `BUILD_ONLY`.
  VectorCraft's wheel is at 96 of PyPI's 100 MiB: a larger release needs a higher limit from PyPI.
