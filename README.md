<!-- this_file: README.md -->

# mcruft

Assemble pages from PDFs, slide decks, vector artwork and images through one Python API.
Keep native source files, choose between editability and visual fidelity, and inspect
what each conversion loses.

[Documentation](https://code.twardoch.com/mcruft/) ·
[Python API](https://code.twardoch.com/mcruft/reference/api/) ·
[PyPI](https://pypi.org/project/mcruft/) ·
[Issues](https://github.com/twardoch/mcruft/issues)

## Install

Python 3.12 or later, in a virtual environment:

```bash
uv pip install mcruft                   # inspect and assemble PDFs; inspect PPTX/SVG/images
uv pip install 'mcruft[libs]'           # add PDF/SVG rendering and PSD inspection
uv pip install 'mcruft[engines]'        # five adapters; supply the product CLIs
uv pip install 'mcruft[all]'            # everything, including binaries (macOS arm64 only)
```

`pip install` accepts the same names. The core and adapters are pure Python.
The five bundled CLI wheels and native PDF binding currently support **macOS arm64 only**;
`[all]` fails to resolve elsewhere. On other platforms, install core or adapters and
provide compatible CLIs. Those product runtimes have not been tested here.
No package downloads a product binary at runtime.

Eight more adapters are not on PyPI yet and install from this repository: WordCraft (DOCX, ODT, RTF),
GridCraft (XLSX), FigCraft (Figma, Penpot), CADCraft (DXF, DWG), LightCraft (raw, TIFF, WebP, AVIF),
FilmCraft and EffectCraft (video) and SoundCraft (audio). For example:

```bash
uv pip install "mcruft-wordcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_wordcraft"
```

## Assemble a document

```python
import mcruft

doc = mcruft.open("input.pdf")
doc.add_file("appendix.pdf")
doc.move_page(0, len(doc.pages) - 1)
doc.save("assembled.mcruft")
report = doc.export("assembled.pdf", policy="editable")
print(report.outputs)
for loss in report.losses:
    print(loss.kind, loss.detail)
```

This example needs only core. Pages are zero-based. A `.mcruft` file is a folder:
`manifest.json` orders page references, `assets/` preserves native files, `derived/`
holds generated edits, and `previews/` optionally holds single-page PDFs.

[Run the self-contained first-document tutorial](https://code.twardoch.com/mcruft/guide/first-document/).

## Convert with an explicit policy

```python
report = mcruft.convert("art.svg", "art.pdf", policy="editable")  # requires VectorCraft
report = mcruft.convert("art.svg", "art.png", policy="fidelity")  # resvg-py or VectorCraft
```

`editable` keeps usable structure where supported; `fidelity` prioritises appearance,
possibly outlining text or rasterising pages. Each operation returns a `Report` with
outputs, backend/version, losses and warnings. Unsupported routes raise `UnsupportedRoute`.
Neither policy promises a lossless round trip.

PDF fidelity exports use a VectorCraft outline pass, which can drop links, annotations
and forms. PNG only accepts fidelity. Image-based PPTX exports need DeckCraft and keep
appearance as slide-sized pictures. See the
[tested conversion matrix](https://code.twardoch.com/mcruft/reference/specification/#5-conversion-and-export-matrix-mvp).

## Choose an engine

| Adapter              | Purpose                                                      |
| -------------------- | ------------------------------------------------------------ |
| `mcruft-vectorcraft` | SVG/PDF/AI/vectorcraft conversion, text outlining            |
| `mcruft-deckcraft`   | PPTX/deckcraft conversion, PDF/PNG slides, decks from images |
| `mcruft-photocraft`  | PNG/JPEG/PSD/pcraft conversion                               |
| `mcruft-pdfcraft`    | PDF rendering/extraction, optional native page operations    |
| `mcruft-designcraft` | IDML/designcraft exports (sample-based verification)         |

Each adapter's `[bundled]` extra adds its `mcruft-<product>-bin` wheel. PdfCraft's
`[native]` extra adds `mcruft-pdfcraft-native`. Every distribution exposes `[all]`.
Bundle release versions describe packaging; embedded CLI versions retain upstream numbers.

```python
for engine in mcruft.engines():
    print(engine.name, engine.available, engine.version)
```

CLI lookup: `$MCRUFT_<PRODUCT>_CLI`, then bundled wheel, then `PATH`.
The router prefers verified capabilities, then native, library, CLI and MCP backends.
With `mcruft[mcp]` installed, an adapter's own engine object opens the product's MCP API:
`from mcruft_deckcraft import engine`, then `await engine.session(read_root, write_root)`.

## Scope

mcruft covers paged 2D documents, page-level editing handoffs and text changes in single
frames (`page.load_frames()`, `frame.set_text()`). Video stills become pages and pages become
video. Placing other content back into frames remains future work.
Reference-product file support is bounded by the engines, not full application compatibility.

## Develop

```bash
uv sync --locked --all-packages --all-extras
source lib/guard.sh && run_gates   # lint, format, types, tests with 100% coverage
./build.sh
```

`./install.sh` installs local engines and extras; it can use wheels in `dist/`.
`./build.sh` builds the six pure-Python packages that are on PyPI. The native binding and licensed
CLI bundles have separate builders. See the
[development guide](https://code.twardoch.com/mcruft/development/).

Documentation source is `src_docs/md`, configured by `src_docs/mkdocs.yml`.
Pushes to main build ProperDocs + MaterialX into `docs/` and deploy GitHub Pages.
Release tags use hatch-vcs. `./release.sh [patch|minor|major]` stamps the changelog and
pushes a tag; `./publish.sh [vX.Y.Z]` asks the release workflow to create it. Either way
GitHub Actions builds the six packages, cuts the GitHub release and publishes to PyPI
through trusted publishing (no token). `./publish-binary.sh <package>` releases a
`-bin` or native wheel built on this Mac.

Licence: Apache-2.0. Bundled upstream code retains its own licences and attribution.
Product names describe the engines mcruft drives; they do not imply affiliation.
