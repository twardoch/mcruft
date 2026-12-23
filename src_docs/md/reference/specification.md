---
this_file: src_docs/md/reference/specification.md
---

# mcruft specification (MVP, v0.1)

mcruft is a Python API for paged 2D documents. It treats documents as ordered pages that point
into native files, and it routes each operation to whichever engine can do it: an ArtCraft CLI, an
ArtCraft MCP server, a native binding to ArtCraft Rust crates, or a third-party format library.
The engines are means, not the model.

Evidence: `src_docs/md/research/products/`, `src_docs/md/research/native-libs.md`,
`src_docs/md/research/conversion-probe.md`, `src_docs/md/research/wheels-and-probe-2.md`. A route marked ✓ was
run on the cited input; ~ is documented but not run; ✗ is unsupported, with a reason.

## 1. Principles

1. **Index, don't ingest.** A document is a list of pages, each a reference to a page inside a
   native asset (`deck.pptx#2`, `art.vectorcraft#0`, `scan.pdf#5`). Assets are stored as they are
   and are never translated into an internal format.
1. **Two policies, always.** Every conversion and every export takes `policy="editable"` (keep
   structure; may lose appearance) or `policy="fidelity"` (keep appearance; may lose structure).
   There is no default: the caller must choose. When a policy is impossible for a route, mcruft
   raises `UnsupportedRoute` with the reason. Neither policy is ever silently substituted for the
   other.
1. **Losses are data.** Every operation returns a `Report` with losses and warnings. Engine
   warnings are passed through verbatim.
1. **One coordinate convention.** Points (1/72 in), origin top-left, y down; pages are 0-based in
   the API. Adapters convert: PdfCraft and DesignCraft exports are 1-based; DesignCraft rects are
   `[x0,y0,x1,y1]` and DeckCraft rects `[x,y,w,h]`; pixel images use their DPI metadata, else
   72 dpi (1 px = 1 pt).
1. **Small core.** The `mcruft` core is pure Python, with dependencies limited to `pypdf`,
   `python-pptx` and `Pillow`. The optional `libs` extra adds pypdfium2, resvg-py and
   psd-tools; individual extras are `pdf`, `svg` and `psd`. Product engines are separate packages.

## 2. Object model

```text
Document
  meta: title, created, modified
  assets: {asset_id: Asset}
  pages: [Page]
  media: [Media]                # see §8

Asset                           # one file inside the package (or an external path before saving)
  id, path, media_type, sha256
  role: source | derived | preview
  derived_from: asset_id | None
  via: {engine, engine_version, op, policy} | None

Page
  id, size: (w, h) pt
  source: {asset: asset_id, index: int}   # page/slide/artboard inside the asset
  preview: asset_id | None                # single-page PDF (role=preview)
  frames: [Frame]                         # in memory only; filled by page.load_frames()

Frame                           # discriminated on `kind`; see §7.1
  id, kind: text | vector | image | media | group
  bbox: (x, y, w, h) pt, axis-aligned, from the page's top left; rotation: deg, clockwise
  asset: asset_id | None, text: str | None, children: [Frame], time: (start_s, end_s) | None

Media
  id, asset, kind: video | audio, duration_s
```

Product mapping: DeckCraft slides, VectorCraft artboards (a multi-page PDF imports as one artboard
per page, ✓), DesignCraft pages and PdfCraft pages all become a `Page`. A PhotoCraft image has no
pages and becomes one implicit page.

## 3. `.mcruft` package

```text
Talk.mcruft/
  manifest.json            # the only file mcruft must understand
  assets/                  # native files, write-once: deck.pptx, poster.vectorcraft, scan.pdf, photo.psd
  derived/                 # outputs of mcruft operations (provenance in the manifest)
  previews/page-0000.pdf   # optional single-page PDF per page (Keynote-style thumbnails)
```

`manifest.json`, schema_version 1:

```json
{
  "schema_version": 1,
  "generator": "mcruft 0.1.0",
  "meta": {"title": "Talk", "created": "2026-10-25T12:00:00Z", "modified": "2026-10-25T12:00:00Z"},
  "assets": {
    "a1": {"path": "assets/deck.pptx", "media_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "sha256": "…", "role": "source"},
    "p0": {"path": "previews/page-0000.pdf", "media_type": "application/pdf", "sha256": "…", "role": "preview",
            "derived_from": "a1", "via": {"engine": "deckcraft-cli", "engine_version": "0.10.0", "op": "export_pages", "policy": "editable"}}
  },
  "pages": [
    {"id": "pg0", "size": [960, 540], "source": {"asset": "a1", "index": 0}, "preview": "p0"}
  ],
  "media": []
}
```

Rules:

- **Write-once assets.** `add_file` copies the file into `assets/` once. If the name is taken, it
  appends `-1`, `-2`, and so on. Saves never rewrite assets. `manifest.json` is written via a temporary file and `os.replace`,
  which is atomic; `save(previews=True)` regenerates `previews/` before that. Saving to a new path copies the referenced
  assets there.
- **Trust boundary on load.** Paths must be relative POSIX paths that stay inside the package after
  resolution. Absolute paths, `..`, and symlinks are rejected (`PackageError`). An unknown
  `schema_version` raises `UnsupportedSchema`.
- **Hashes.** `sha256` is checked on load. A mismatch is a warning, because the user may have
  edited the asset in its own app. `doc.refresh()` recomputes hashes and drops stale previews.
- **Frames are not persisted** in v1; they are recomputed by inspection.
- Paths passed to CLIs are absolute, so a filename starting with `-` is never read as a flag.

## 4. Engines and routing

An engine wraps one backend and declares capabilities:

```text
Capability(op, src, dst, policy, verified_with: "<engine> <version>" | None, note)
backend kinds: cli | mcp | native | lib
ops: convert, export_pages, outline_text, build_deck, extract_pages, combine, set_text,
     place_media, export_stills, build_video
     (+ Engine.inspect(path), Engine.frames(path, index), Engine.probe(path))
```

- `convert` turns a whole file into another format.

- `export_pages` writes selected 0-based pages (`opts["pages"]`) into one PDF, or into one PNG
  per page named `stem-NNNN.png` (`opts["dpi"]`).

- `outline_text` is the VectorCraft pass in §5.1.

- `build_deck` places PNGs on blank slides (DeckCraft).

- `extract_pages` and `combine` are PDF page operations (lib: pypdf).

- Composite routes (fidelity via the outline pass, pages → deck) live in the core, so no product
  engine depends on another.

- Routing picks, among the engines that are available and declare the capability: verified ones
  first, then the backend order `native > lib > cli > mcp`. `engine="…"` pins a choice. `lib`
  capabilities count as verified when a unit test covers them.

- Engines register through the entry-point group `mcruft.engines`. The core registers its `lib`
  engine; each `mcruft_<product>` package registers its product engine.

- CLI binary lookup: `$MCRUFT_<PRODUCT>_CLI`, then the `mcruft_<product>_bin` package (bundled,
  §9), then `PATH`. A missing binary marks the engine unavailable. A version older than the
  declared `min_version` adds a warning to the Report.

- **MCP** (`[mcp]` extra, official `mcp` Python SDK): `engine.session()` opens
  `<product>-cli mcp` over stdio, with `--automation-read-root` and `--automation-write-root` set
  to the roots the caller passes (VectorCraft also gets `--headless`). It exposes `call(tool, args)`.
  It is for interactive multi-step work; no MVP route depends on it. The MVP has one smoke test.

### Inspect (how pages are discovered)

| Format            | Engine                                                    | Pages, size                                    |
| ----------------- | --------------------------------------------------------- | ---------------------------------------------- |
| pdf               | lib: pypdf                                                | page count, MediaBox                           |
| pptx              | lib: python-pptx                                          | slide count, slide size                        |
| svg               | lib: XML `viewBox`/`width`/`height`                       | one page                                       |
| png, jpg          | lib: Pillow                                               | one page, px → pt via DPI                      |
| vectorcraft, ai   | cli: `vectorcraft-cli info`                               | artboards                                      |
| psd               | lib: psd-tools when installed, else `photocraft-cli info` | one page, px → pt via resolution (else 72 dpi) |
| pcraft            | cli: `photocraft-cli info`                                | one page                                       |
| idml, designcraft | cli: `designcraft-cli run --in X --cmd document.inspect`  | pages                                          |

## 5. Conversion and export matrix (MVP)

| Route                               | `editable`                                                                                    | `fidelity`                                                                                  |
| ----------------------------------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| pptx → pdf                          | ✓ deckcraft `convert`: text selectable, fonts embedded; Loss `raster` (slide art rasterised)  | ✓ deckcraft export, then VectorCraft outline pass (§5.1): no font dependency; Loss `layout` |
| pptx → png                          | ✗ raster is not editable                                                                      | ✓ deckcraft `convert` / `run --export` per slide                                            |
| pptx → single-slide pdf             | ✓ deckcraft `run --export x.pdf --export-params {"slides":[i]}`                               | same + outline pass                                                                         |
| pptx ↔ deckcraft                    | ✓ deckcraft `convert`                                                                         | ✗ (same route; use editable)                                                                |
| svg → pdf                           | ✓ vectorcraft `convert` (fonts embedded)                                                      | ✓ vectorcraft `run … type.createOutlines --export` (no fonts)                               |
| svg → png                           | ✗                                                                                             | ✓ vectorcraft `convert`; ✓ lib resvg-py (extra `libs`)                                      |
| pdf → svg                           | ✓ vectorcraft `convert` (text stays `<text>`)                                                 | ✓ vectorcraft `run … type.createOutlines --export .svg`                                     |
| pdf → png                           | ✗                                                                                             | ✓ pdfcraft `render --page N`; ✓ lib pypdfium2 (extra `libs`)                                |
| pdf → pdf (outlined)                | n/a                                                                                           | ✓ outline pass, 1-page and 4-page inputs                                                    |
| pdf → psd                           | ✗ layers not rebuilt                                                                          | ✓ vectorcraft `convert`                                                                     |
| png → pdf                           | as fidelity (an image has no structure to keep, so both policies use the same route; no Loss) | ✓ photocraft `convert`                                                                      |
| png ↔ psd, psd → pcraft             | ✓ photocraft `convert`                                                                        | same                                                                                        |
| png/jpg page → png (`export_pages`) | ✗                                                                                             | ✓ lib: Pillow (RGBA; ICC profile not kept, reported as Loss `effects`)                      |
| any page → png (`export`, `render`) | ✗ raster targets accept only `fidelity`; `policy="editable"` raises `UnsupportedRoute`        | ✓ per-source route                                                                          |
| idml/designcraft → pdf, png, pptx   | ~ designcraft `run --in --export` (✓ from `--sample` only)                                    | ~ same + outline pass                                                                       |
| pages → pptx deck                   | ✗ no verified pdf→editable-slide route                                                        | ✓ render pages to PNG, deckcraft `run` with blank slides + full-bleed `insert.picture`      |
| extract / combine pdf pages         | ✓ lib: pypdf                                                                                  | same                                                                                        |

### 5.1 Outline pass

The pass runs `vectorcraft-cli run --in in.pdf --cmd select.all --cmd type.createOutlines --export out.pdf`. It is verified for 1-page and 4-page PDFs (no `/FontFile` remains). Because VectorCraft
re-imports the PDF, the Report always adds `Loss(kind="layout", detail="re-imported via VectorCraft: links, annotations and forms may be dropped")` and passes VectorCraft's warnings
through, for example CMYK conversion of RGB images.

VectorCraft refuses the command when it can select no text, as in a scan or a blank page. The pass then copies the
document when source and target formats match, exports it without outlining otherwise, and adds a
warning in both cases. Locked layers are unlocked first. Every result is checked for live
text left in hidden layers, forms or annotations (Loss `fonts`). When VectorCraft re-imports a PDF
with layers, it flattens the visible ones and drops hidden ones (Loss `unsupported`).

### 5.2 Document export pipeline

Adapters keep these guarantees whatever the installed CLI's defaults are:

- Page selections keep their order and duplicates. Where a CLI drops duplicates (DesignCraft,
  VectorCraft), the adapter exports each page once or singly and assembles the PDF with pypdf.
- Editable PDFs from VectorCraft embed the native document. CLIs that no longer do so by
  default get `--preserve-editing`; a partial selection cannot carry it and yields a warning. Combining
  several source files or outlining text drops it, reported as Loss `unsupported`; repeating pages
  drops it with a warning. An outlined PDF embeds VectorCraft's outlined copy, also with a warning.
- Extracted and combined pages keep the visibility and locks of PDF layers.
- Every part must have as many pages as requested; otherwise the export fails and leaves an existing
  target untouched.

`doc.export(path, policy=…)` over pages from several assets proceeds as follows:

1. Group consecutive pages by source asset.

1. Export each asset's pages to PDF. mcruft tries, in order:

   - `export_pages` with the requested policy;
   - `export_pages` with the editable policy (the fidelity variant is the outline pass in step 5);
   - for single-page sources, `convert` to PDF.

   Raster sources (png, jpg, psd, pcraft) use their only route, which is fidelity, for both
   policies (see the png → pdf row).

1. Extract the needed page indexes (pypdf).

1. If there are several groups or an outline pass follows, combine in document order (pypdf) into a temporary file in the target directory.

1. If `fonts="outline"`, run the outline pass on the result.

1. Move the result onto the target with `os.replace`. A failed export leaves no file at the
   target. A target path that is one of the document's assets is refused (`PackageError`).
   `Page.render` and PNG export write through a temporary directory and never touch other files
   next to the target.

`policy="fidelity"` implies `fonts="outline"` and `policy="editable"` implies `fonts="embed"`.
The caller may override `fonts`. A `.png` target writes `stem-0000.png`, and so on, one per page;
a `.pptx` target uses the pages → deck route.

### 5.3 Laid-out documents

WordCraft, GridCraft, FigCraft, CADCraft and LightCraft share one adapter base. It exports the whole
document to PDF, takes the requested pages with pypdf and renders PNG pages with pypdfium2. The CLIs'
own page selection sorts or drops pages, and plain `convert` covers only part of some documents.

| Sources               | One page is                                      | Policy and losses                                          | Other targets                 |
| --------------------- | ------------------------------------------------ | ---------------------------------------------------------- | ----------------------------- |
| docx, odt, rtf        | a laid-out page                                  | `editable`                                                 | each other, html, md, txt     |
| xlsx                  | a printed page of the visible sheets                 | `editable`                                                 | csv: active sheet, with a Loss |
| figcraft, fig, penpot | a top-level frame                                | `editable`                                                 | each other                    |
| dxf, dwg              | the model space (page 0), then each layout       | `editable`; Loss `fonts`, as stroke fonts become lines     | each other                    |
| dng, tiff, webp, avif | the developed photo, 1 px = 1 pt                 | `fidelity` for both policies, like other images            | none                          |

`fidelity` PDFs add the outline pass (§5.1), as for every route that keeps live text. None of these
adapters declares pdf, png, jpg, svg or pptx sources, so existing routes do not change.

EffectCraft treats the active composition of an `.ecproj` as a video (§8) and renders it to mp4.
Multi-page TIFFs contribute their first image, with a Loss. SoundCraft reads audio durations and converts to 24-bit wav, aiff or flac. Audio and video routes are
`fidelity` only.

## 6. Python API (MVP)

```python
import mcruft

doc = mcruft.open(path)                       # .mcruft folder, or any inspectable file (1-asset doc, unsaved)
doc = mcruft.new(title="Talk")
doc.add_file(path) -> list[Page]              # copies the file in on save; appends its pages
doc.remove_pages(indexes); doc.move_page(i, to)
doc.split() -> list[Document]                 # manifest-level: one doc per page, sharing asset files
mcruft.merge(docs) -> Document                # manifest-level concatenation
doc.save(path=None, previews=False) -> Report # previews = single-page PDFs via the editable export (fonts embedded, no outline pass)
doc.refresh() -> Report

doc.export(path, *, policy, pages=None, fonts=None, dpi=150) -> Report      # .pdf, .png, .svg (1 page), .pptx
mcruft.convert(src, dst, *, policy) -> Report
# Without a convert capability, use export_pages at the same policy: multi-page PNG outputs are stem-NNNN.png; a single page writes exactly dst.
mcruft.convert_editable(src, dst) -> Report   # == convert(policy="editable")
mcruft.convert_fidelity(src, dst) -> Report   # == convert(policy="fidelity")
page.render(path, dpi=150) -> Report          # always fidelity
page.load_frames() -> list[Frame]             # pptx, deckcraft, idml, designcraft
frame.set_text(text) -> Report                # text frames; edits a derived copy
page.place_media(media, rect) -> Report       # pptx, deckcraft

doc.add_media(path) -> Media                  # §8
doc.keyframes_to_pages(media, times) -> list[Page]
doc.pages_to_keyframes(path, seconds=5, pages=None, fps=30, dpi=150) -> Report

mcruft.engines() -> list[EngineInfo]          # name, kind, available, version, capabilities

Report: op, policy, engine, engine_version, outputs: list[Path], losses: list[Loss], warnings: list[str]
Loss: kind ("raster"|"fonts"|"layout"|"effects"|"media"|"unsupported"), detail, page: int | None
```

`Loss.page` is the 0-based position in the exported selection, the same number PNG files carry. A step
that works on several pages of one asset repeats its loss for each of them. It is `None` for losses
of a step that processes the whole result, such as the outline pass, and for `convert`.

Errors: `McruftError` → `UnsupportedRoute`, `EngineUnavailable`, `EngineFailed` (non-zero exit;
includes the command line and the end of stderr, or of stdout if stderr is empty; also a file that a format library cannot parse),
`UnsupportedSchema`, `PackageError`. Opening a missing file raises
`FileNotFoundError`.

## 7. Round trip to a specialist engine

MVP: **page-level only.** `with page.edit_in("photocraft") as path:`

1. Produces a working file that the engine can edit.
   - If the engine natively reads the source asset's format (DeckCraft: pptx/deckcraft;
     PhotoCraft: png/jpg/psd/pcraft; VectorCraft: svg/ai/vectorcraft/pdf; PdfCraft: pdf;
     DesignCraft: idml/designcraft), the working file is a copy of the whole asset, and the page
     keeps its index.
   - Otherwise the page is converted once, with the **editable** policy, to the engine's format:
     PhotoCraft gets `.psd`, VectorCraft `.vectorcraft`, PdfCraft a single-page `.pdf`. The page
     index becomes 0.
   - If no editable route exists, mcruft raises `UnsupportedRoute`. It never hands over a
     rasterised picture as an "editable" page.
1. Yields the path for the caller (CLI, MCP session or GUI) to edit.
1. On exit, if the hash changed, adds the file as a `derived` asset with provenance and points
   `page.source` at it. Later exports use the edited asset, and the preview is dropped.
   If the edited file no longer has the page, mcruft raises `EngineFailed`, leaves the page as it
   was and keeps the edited file.

### 7.1 Frames

`page.load_frames()` asks DeckCraft (pptx, deckcraft) or DesignCraft (idml, designcraft) for the items
on the page; opening a document never needs a CLI. Adapters convert to the conventions in §2:
DesignCraft reports spread coordinates and counter-clockwise angles, DeckCraft unrotated boxes.
Children of a DeckCraft group keep the group's own coordinates, because the CLI does not expose the
group transform; children of a rotated DesignCraft group are listed as if it were not rotated.
DesignCraft items belong to the page that contains their centre; pasteboard items
belong to none. Kinds without a counterpart (tables) become `group` without children, or `vector`.

`frame.set_text(text)` runs inside the §7 edit transaction, so the source asset stays untouched and
only this page uses the edited copy. mcruft reads the page back and raises `EngineFailed` if the
engine ignored the edit, changed another frame, or renumbered frames. It raises `ValueError` if the
frames in the file are no longer the loaded ones. DesignCraft text with tables, footnotes, endnotes,
notes, anchored objects, index entries or cross-references is refused (`UnsupportedRoute`), because
replacing it deletes them. Page numbers, variables and similar appear as single private-use
characters (U+E000 is the page number); they stay only if the new text repeats them. DesignCraft drops
the editorial notes of IDML files (Loss `unsupported`). Both engines give all new text the format of the old first run (Loss
`effects`); text linked through several DesignCraft frames is replaced as a whole (Loss `layout`).
Loaded frames are refreshed afterwards. Any other edit empties `page.frames`.

`frame.set_image(path)` puts a PNG or JPEG file, for example one edited in PhotoCraft, into an image
frame in the same way (`picture.change`, `file.place`). The frame keeps its id, box and rotation;
mcruft raises `EngineFailed` if any frame on the page moved or changed. The image is embedded, and
turned upright first if it has an EXIF orientation, which the engines treat differently. The old crop
is discarded: DeckCraft stretches the new image to the frame and DesignCraft fills the frame and crops
(Loss `layout` when the proportions differ, or when they cannot be told because the frame is turned by
about 45 degrees or is in a rotated group). Vector, media, table and group frames cannot be written back, because neither
engine has a command that replaces them in place.

## 8. Time-based media

`Media` items reference video or audio assets and have no page of their own. FilmCraft reads and
renders them; DeckCraft embeds them.

- `doc.add_media(path)` probes the file (kind, duration) and attaches it.
- `doc.keyframes_to_pages(media, times)` appends one image page per time in seconds, in the given
  order. The stills are `derived` assets of the video. Times must lie inside the video, because
  FilmCraft renders black past the end without failing.
- `doc.pages_to_keyframes(path, seconds=5, pages=None, fps=30, dpi=150)` writes a silent H.264 `.mp4`
  that shows each page for its duration. The first page sets the frame size, rounded up to even
  pixels; pages with other proportions are fitted onto white (Loss `layout`).
- `page.place_media(media, rect)` embeds media on a pptx or deckcraft slide through the §7
  transaction, and fails if the slide does not gain a media frame.

An EffectCraft project only references its footage: moving the footage turns later stills black.
Engine warnings about stills are issued as Python warnings.

Writing an editable FilmCraft project is not offered: it would reference temporary page images.

## 9. Repository and distributions

```text
pyproject.toml                  core package metadata (installable workspace root)
packages/mcruft/                 core (model, package I/O, router, Report, lib engine, CLI + MCP runners)
packages/mcruft_<product>/       ×13: engine declaration + command adapters (pure Python, entry point)
native/mcruft_pdfcraft_native/   maturin/PyO3 proof binding; NOT a uv workspace member
tools/bundle_cli.py              builds the mcruft-<product>-bin wheels
```

- **Distributions.**

  - `mcruft` (pure). This is the metapackage: `mcruft[engines]` pulls in the five
    `mcruft-<product>` packages, and `mcruft[mcp]` adds the MCP SDK.
  - `mcruft-<product>` (pure, `py3-none-any`), each with a `[bundled]` extra that pulls in
    `mcruft-<product>-bin`.
  - `mcruft-<product>-bin`, a separate distribution: a platform wheel containing
    `mcruft_<product>_bin/bin/<product>-cli`, thinned to one architecture, plus a NOTICE, and the
    product's licence notices. `publish-binary.sh` takes the CLI from the signed upstream release and
    the notices from both that release and its source tag, because neither has all of them.
  - The MVP builds `macosx_11_0_arm64` only. With current CLIs the wheels take 45 to 97 MiB, under PyPI's
    100 MiB default file limit; VectorCraft is the largest and leaves little room to grow.

- **Native binding.** Pin every crate from one repo to the commit of the release tag that matches
  the installed CLI. Link only model, format, render and pdf-level crates. Copy only the `hayro`
  and `lopdf` `[patch.crates-io]` entries. The proof binding covers PdfCraft page count, extract
  and combine. It is built on demand (`maturin build`), not by `uv sync`.

- **Installation.** The workspace root installs the core. Every distribution exposes
  `all`; `mcruft[all]` includes all engine extras, CLI bundles, optional libraries,
  MCP and the PdfCraft native extension. The installer uses `--no-config` to bypass
  source-workspace exclusions for unpublished binary/native wheels.

- **Unreleased adapters.** The FilmCraft, WordCraft, GridCraft, FigCraft, CADCraft, LightCraft,
  EffectCraft and SoundCraft packages have no PyPI project yet. They install from the repository and
  stay out of `build.sh` and the `engines` and `all` extras, which would otherwise not resolve.

- **Release tooling.** Six pure-Python workspace packages share canonical `vMAJOR.MINOR.PATCH`
  tags and generated hatch-vcs version files. Clean-tree gates precede a changelog stamp and
  gitnextver commit/tag/push; the tag makes GitHub Actions build once and send the same
  files to the GitHub release and PyPI. Bundled CLI wheels
  and the native crate are built separately on macOS arm64; the CLI builder accepts
  an explicit packaging version while recording the unchanged upstream executable version.

- **Publication recovery.** `release.yml` can be dispatched again for an existing tag. It
  reuses the files of the existing GitHub release instead of rebuilding, and skips those
  PyPI already has, so an interrupted upload resumes with identical bytes. This covers releases that
  hold only the six pure packages; v1.0.0 also carries binary wheels and is refused.

## 10. Out of scope for the MVP

- Bundled CLI wheels for the products in §5.3 and §8.
- Write routes through the libraries (pypdf-based authoring, psd-tools saving) are deferred.
- Frame-level write-back.
- A layout engine.
- Zipped packages.
- x86_64, Linux and Windows binary wheels.
- MCP-driven GUI automation.
- Faithful Office rendering outside the ArtCraft engines.
