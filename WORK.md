---
this_file: WORK.md
---

# Work status

## Backlog and batch 2 (2026-12-23)

Done:

- Every item of the previous `TODO.md`: page numbers on losses, translated library errors, outlining of
  documents without text, concurrent engine probing, frames with `set_text` and `set_image`, media, batch-2 adapters.
- Five independent reviews (the released code and each round of fixes and features); all their
  findings are fixed. The most serious one exposed hidden PDF layers in every PDF export.
- Bundled CLI wheels rebuilt from current releases with complete licence notices; licences checked.

Results: all gates pass with 100% line and branch coverage, with and without the product CLIs. DeckCraft,
DesignCraft and VectorCraft adapters also pass against the older CLIs in the published bundles.

Not released: nothing of this is on PyPI. `CHANGELOG.md` lists it under Unreleased; next steps are in
`PLAN.md`.
