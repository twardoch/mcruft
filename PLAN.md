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

## Open

Nothing is planned. When a CLI has a newer release, rebuild its wheel with `./publish-binary.sh`.
VectorCraft's is at 95 of PyPI's 100 MiB, so a larger one first needs a higher limit from PyPI.
