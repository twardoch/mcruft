---
this_file: src_docs/md/reference/packages.md
---

# Packages and engines

The core and adapters share one release version; bundles and the native wheel are versioned
separately and stay at **1.0.0**. Adapter versions describe mcruft's
integration; bundled CLI executable versions remain the upstream versions shown below.
The core and adapters require Python 3.12+. Bundles/native wheels target macOS arm64.

| Distribution                                                               | Purpose                                                 | Runtime / extra                                      |
| -------------------------------------------------------------------------- | ------------------------------------------------------- | ---------------------------------------------------- |
| [mcruft](https://pypi.org/project/mcruft/)                                 | Document API, package I/O, native-format library engine | `engines`, `libs`, `pdf`, `svg`, `psd`, `mcp`, `all` |
| [mcruft-vectorcraft](https://pypi.org/project/mcruft-vectorcraft/)         | SVG/PDF/AI/vectorcraft adapter and outlining            | VectorCraft CLI; `bundled`, `all`                    |
| [mcruft-deckcraft](https://pypi.org/project/mcruft-deckcraft/)             | PPTX/deckcraft conversion, slide rendering, image decks | DeckCraft CLI; `bundled`, `all`                      |
| [mcruft-photocraft](https://pypi.org/project/mcruft-photocraft/)           | PNG/JPEG/PSD/pcraft conversion                          | PhotoCraft CLI; `bundled`, `all`                     |
| [mcruft-pdfcraft](https://pypi.org/project/mcruft-pdfcraft/)               | PDF rendering/extraction; native engine registration    | PdfCraft CLI; `bundled`, `native`, `all`             |
| [mcruft-designcraft](https://pypi.org/project/mcruft-designcraft/)         | IDML/designcraft export                                 | DesignCraft CLI; `bundled`, `all`                    |
| [mcruft-vectorcraft-bin](https://pypi.org/project/mcruft-vectorcraft-bin/) | Bundled VectorCraft CLI                                 | Upstream 0.16.0; `all`                               |
| [mcruft-deckcraft-bin](https://pypi.org/project/mcruft-deckcraft-bin/)     | Bundled DeckCraft CLI                                   | Upstream 0.10.0; `all`                               |
| [mcruft-photocraft-bin](https://pypi.org/project/mcruft-photocraft-bin/)   | Bundled PhotoCraft CLI                                  | Upstream 0.15.1; `all`                               |
| [mcruft-pdfcraft-bin](https://pypi.org/project/mcruft-pdfcraft-bin/)       | Bundled PdfCraft CLI                                    | Upstream 0.13.0; `all`                               |
| [mcruft-designcraft-bin](https://pypi.org/project/mcruft-designcraft-bin/) | Bundled DesignCraft CLI                                 | Upstream 0.12.0; `all`                               |
| [mcruft-pdfcraft-native](https://pypi.org/project/mcruft-pdfcraft-native/) | PyO3 PDF page count, extraction and combination         | CPython 3.12+ abi3; `all`                            |

## Adapters without a PyPI project

These install from the repository, for example
`uv pip install "mcruft-wordcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_wordcraft"`.
Each needs its product CLI. PNG pages also need `mcruft[pdf]`.

| Distribution         | Reads                               | Tested with CLI |
| -------------------- | ----------------------------------- | --------------- |
| `mcruft-wordcraft`   | DOCX, ODT, RTF pages                | 0.21.0          |
| `mcruft-gridcraft`   | XLSX printed pages                  | 0.20.0          |
| `mcruft-figcraft`    | FigCraft, `.fig` and Penpot frames  | 0.21.0          |
| `mcruft-cadcraft`    | DXF and DWG model space and layouts | 0.22.1          |
| `mcruft-lightcraft`  | DNG, TIFF, WebP and AVIF photos     | 0.23.0          |
| `mcruft-filmcraft`   | video and audio files               | 0.21.1          |
| `mcruft-effectcraft` | EffectCraft projects, as video      | 0.26.0          |
| `mcruft-soundcraft`  | audio files                         | 0.21.0          |

`.fig` and DWG were tested only with files the ArtCraft tools wrote, not with files from Figma or
AutoCAD. Raw support was tested with DNG only.

## Notes

The native binding is registered by `mcruft-pdfcraft`; installing the binding alone does
not install the unified engine adapter. CLI wheels provide an importable `BIN` path,
not shell console scripts. Adapters locate that path automatically.

The DesignCraft routes were exercised with generated sample documents; arbitrary IDML
compatibility is unverified. AI support is bounded by VectorCraft's importer. Adobe,
Microsoft and other reference-product names describe file compatibility goals; they do
not imply complete application compatibility or affiliation.

For every route's policy and evidence level, use the [conversion matrix](specification.md#5-conversion-and-export-matrix-mvp).
