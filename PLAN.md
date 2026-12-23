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

## 1. Report quality

- Attribute losses to pages: fill `Loss.page` in `pdf_pages` and `png_pages`.
  Check: a mixed export names the page behind each loss.
- Wrap remaining raw library errors (pypdf, python-pptx, XML) in `EngineFailed`.
  Check: corrupt PDF, PPTX and SVG inputs each raise a `McruftError`.
- Handle the outline pass on a document without text or artwork.
  Check: a blank PDF exports under `fidelity` with VectorCraft installed.

## 2. Engine probing

- Probe CLI versions concurrently in `engines()`; today each binary is started in turn.
  Check: the total is close to the slowest single probe.

## 3. After the MVP (SPEC §8 and §10)

- Populate `frames`, then `frame.set_text` through DeckCraft and DesignCraft.
- Time-based media operations.
- Batch-2 products.
