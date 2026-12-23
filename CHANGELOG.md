---
this_file: CHANGELOG.md
---

# Changelog

## Unreleased

- Release the WordCraft, GridCraft, FigCraft, CADCraft, LightCraft, FilmCraft, EffectCraft and
  SoundCraft adapters on PyPI with the core; `mcruft[engines]` and `mcruft[all]` include them.
- Publish bundled CLI wheels 1.0.1 with current CLIs (0.20 to 0.26) and all licence notices.

## v1.0.5 (2026-12-23)

- Add `frame.set_image()`: replace the picture in a PPTX, DeckCraft, IDML or DesignCraft frame, for
  example with a retouched copy.
- `publish-binary.sh` bundles the signed upstream release instead of the installed CLI, adds every
  upstream licence notice, and can build without uploading (`BUILD_ONLY=dist`).
- Add adapters for WordCraft, GridCraft, FigCraft, CADCraft, LightCraft, EffectCraft and SoundCraft:
  DOCX, ODT, RTF, XLSX, `.fig`, Penpot, DXF, DWG, DNG, TIFF, WebP and AVIF files can become pages.
  They are not on PyPI yet; install them from the repository.
- Probe all engines at once in `mcruft.engines()`, because a CLI's first launch can take seconds.
- Add video and audio: `doc.add_media()`, `doc.keyframes_to_pages()`, `doc.pages_to_keyframes()` and
  `page.place_media()`, through DeckCraft and the new `mcruft-filmcraft` package. That package is not
  on PyPI yet; install it from the repository.
- Add `page.load_frames()` and `frame.set_text()` for PPTX, DeckCraft, IDML and DesignCraft pages.
- Fix hidden PDF layers becoming visible when pages are extracted or combined, which every PDF
  export did. Layer visibility and locks are now kept.
- Fix `fidelity` PDF and SVG export of documents without text, such as scans and blank pages.
  It failed because VectorCraft refuses to outline them; they are now kept, with a warning.
- Outline text on locked layers too, and report text that could not be outlined, such as form
  fields, as a `fonts` loss.
- Name the affected page in `Loss.page` for PDF and PNG exports.
- Raise `EngineFailed`, naming the file, for damaged PDF, PPTX, SVG and image files instead of
  leaking the format library's own exceptions.
- Report the embedded native document as lost when an export combines several files. The report
  said it was still inside the PDF. Repeated pages and outlined PDFs are now described correctly.
- Refuse to replace the destination when any part of a mixed or outlined export has the wrong
  number of pages, not only for single-file exports.
- `release.sh` no longer skips a version when run again after a failed push; it prints the push
  command to retry.

## v1.0.4 (2026-12-23)

- Keep the native document VectorCraft embeds when a whole file is exported on its own.
  `export` reported it as embedded but dropped it while combining pages.
- Resume an interrupted release with the files already on GitHub instead of rebuilding them.
- Refuse to package a CLI that is not built for the wheel's architecture.
- Fix the README example for MCP sessions.

## v1.0.3 (2026-12-23)

- Fix DesignCraft PDF export losing repeated pages (`pages=[2, 0, 2]`) with current CLIs.
- Fix VectorCraft editable PDFs silently losing the embedded native document with current
  CLIs, which only keep it on request.
- Type-check all packages with `mypy --strict` and ship `py.typed`, so your type checker sees
  mcruft's annotations. `Page.source` is now described by the `PageSource` typed dict.
- Document every public class and function in the source.
- Raise `UnsupportedRoute` instead of `TypeError` for a presentation without a slide size.
- Write package manifests with normal file permissions instead of owner-only.
- Reach 100% line and branch coverage without needing any product CLI, and enforce it. CI and
  the release workflow now run the same gates.
- Make GitHub Actions the only release builder, so GitHub and PyPI carry identical files, and
  take release notes from this changelog.
- Remove the unused recovery uploader (dispatch `release.yml` again for the same tag instead)
  and the 0.1.x and 1.0.0 publication records.

## v1.0.2 (2026-12-14)

- Add lifecycle script help and safe release/build/publish previews, and refuse to publish
  from a dirty checkout.
- Document publisher registration for all twelve distributions and verify the active
  PyPI Trusted Publishers against the project settings.

## v1.0.1 (2026-11-17)

- Publish the six core and adapter packages, and the binary wheels, through PyPI Trusted
  Publishing instead of permanent tokens.

## v1.0.0 (2026-11-07)

- Move authored documentation into src_docs/md, add complete user guides and references,
  and build ProperDocs + MaterialX into docs on main pushes with Pages deployment.

- Add readable PyPI descriptions, Markdown READMEs and project links for all twelve
  distributions. Allow CLI bundle package versions to differ from upstream executables,
  preserving executable versions and licence provenance.

- Release all twelve core, adapter, bundle and native distributions at 1.0.0;
  verify published hashes, a registry-only full installation and the live documentation.

- Document verified PyPI-only installation of `mcruft[all]==0.1.3`, including
  five bundled CLIs, optional libraries and native PDF extraction/combination.

## v0.1.3 (2026-11-07)

- Publish all five licensed CLI bundles and the PdfCraft native binding to PyPI;
  verify every wheel against its preserved SHA-256 hash.

- `mcruft-pdfcraft-native` 0.1.0: real version and PEP 639 licence metadata; the wheel ships
  mcruft, PdfCraft and every linked crate's licence files (`native/.../licenses/`).

- CLI bundle wheels are built from the official release zips with their licence/attribution
  files (`--license-dir`); arm64 binaries verified against the `macosx_11_0` tag.

- Tests detect embedded fonts by parsing the PDF, not by grepping bytes: the native writer
  uses object streams, which hid `/FontFile2` from the byte search.

- Finish the `0.1.2` PyPI publication: PhotoCraft and VectorCraft wheels and sdists
  uploaded from the preserved artifacts; all twelve files verified by SHA-256, and a
  registry-only `mcruft[engines]==0.1.2` install registers all seven engine entry points
  (`pdfcraft-native` stays unavailable until its binding is published).

- Add a preview-first PyPI recovery tool with hash checks, duplicate skipping,
  explicit upload mode, bounded HTTP behavior and post-upload verification;
  preserve the `0.1.2` retry artifacts and document the next-session handoff.

- Add recursive `all` extras across core, engines, native binding and CLI bundles;
  include the PdfCraft native binding and bypass workspace wheel exclusions in
  the full installer.

- Make the repository root editable-installable as `mcruft`; install local engines,
  MCP/library extras and development tools system-wide through `install.sh`.

## v0.1.2 (2026-10-25)

- Rebuild editable workspace installs when the git commit or tags change (uv `cache-keys`), so local release gates see current hatch-vcs versions.

## v0.1.1 (2026-10-25)

- Add workspace build/install scripts, guarded GitHub/PyPI releases, CI and generated package versions.

- Add optional `pdf`, `svg`, `psd` and combined `libs` extras. Prefer tested library
  routes for PDF/SVG PNG rendering and PSD inspection; serialize PDFium calls, honour
  page selection/DPI, and report rasterization losses and SVG system-font dependence.

- Add the `mcruft[engines]` metapackage extra, which installs all five engine packages.

- Support PSD/pcraft PDF export and previews, report flattened layers, and expose
  matching PhotoCraft fidelity conversions.

- Fall back from whole-file conversion to same-policy page export with consistent
  single-page and numbered multi-page PNG outputs.

- Keep page owners alive and route PDF extraction/combination through the optional
  PdfCraft native adapter when installed.

- Include a redistribution NOTICE in every bundled CLI wheel and warn when upstream
  licence files were not supplied.

- Preserve changed working files across edit/inspection failures; register completed
  edits before inspection and propagate inspection errors with the old page size.

- Refuse editable PNG export, retain fixed-fidelity page rendering, and report an
  effects loss when raster rendering drops an ICC profile.

- Cover editable export fallback, fidelity route priority and the subsequent outline
  pass; remove unused conversion fakes from native-copy tests.

- Support raster pages in PDF exports/previews and DPI-aware PNG export; apply the
  requested-policy, editable-policy and single-page conversion fallbacks.

- Keep native editable assets and page indexes during edit handoffs; refresh edited
  page dimensions and refuse fidelity-only conversions.

- Refuse exports onto assets, stage PDF exports atomically, preserve render siblings,
  reject in-place conversion and report missing destination directories clearly.

- Normalize JPEG/TIFF aliases, validate missing deck images, declare direct PDF
  dependencies and add Apache-2.0 metadata to all six packages.

- Implement core conversion policies, ordered PDF/PNG/SVG/PPTX exports, page rendering,
  preview generation and page edit transactions on top of engine capabilities.

- Raise EngineUnavailable for unavailable pinned engines; expose VectorCraft paged PNG
  export with the standard output naming contract.

- Prefer SVG absolute dimensions over viewBox and support centimetre dimensions.

- Keep engine listing available when a product CLI fails its version check.

- Scaffold the mcruft Python workspace and five separately distributed product engines.

- Implement native-asset folder packages, document assembly, engine routing, format
  inspection, pypdf page operations and optional MCP sessions.

- Add an arm64 CLI wheel builder and pinned optional PdfCraft Rust binding.

- Cover package safety, engine selection, generated document fixtures and wheel hashes
  with offline tests. Product conversion adapters remain deferred to Task 6.
