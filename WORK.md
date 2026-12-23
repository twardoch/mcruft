---
this_file: WORK.md
---

# Work status

## Cleanup, typing and full coverage (2026-12-23)

Done:

- Two adapter bugs caused by newer CLIs are fixed. DesignCraft 0.22 dropped repeated pages;
  VectorCraft 0.26 stopped embedding native editing data in PDFs. Both adapters were checked
  against those CLIs and against the bundled DesignCraft and VectorCraft 1.0.0 wheels.
- The source passes `mypy --strict` (it had 73 errors) and every package ships `py.typed`.
- Adapter commands and error paths are tested without product CLIs, so CI covers them too.
- Obsolete publication records and the unused recovery uploader are removed.
- Local gates, CI and the release workflow run the same `run_gates`.

Results: 100% line and branch coverage of `packages/*/src` and `tools`, both with the real
CLIs and without them.

Earlier work is summarised in `CHANGELOG.md`; next steps are in `PLAN.md`.
