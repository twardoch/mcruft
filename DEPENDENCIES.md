---
this_file: DEPENDENCIES.md
---

# Dependencies

| Dependency                               | Purpose                                                                             |
| ---------------------------------------- | ----------------------------------------------------------------------------------- |
| pypdf                                    | Inspect, extract and combine PDF pages                                              |
| python-pptx                              | Inspect presentation slide dimensions/count                                         |
| Pillow                                   | Inspect image dimensions/DPI and render raster pages at the requested DPI           |
| pypdfium2 (`pdf` or `libs` extra)        | Render selected PDF pages to PNG; bundled PDFium, calls serialized by a module lock |
| resvg-py (`svg` or `libs` extra)         | Render static SVG to PNG at the requested DPI; bundled Rust renderer, system fonts  |
| psd-tools (`psd` or `libs` extra)        | Inspect PSD canvas dimensions and resolution without a CLI                          |
| mcp (optional extra)                     | Official SDK stdio client                                                           |
| hatchling + hatch-vcs                    | Pure Python builds and repository-derived versions                                  |
| pytest + pytest-cov (dev group)          | Offline tests and branch coverage                                                   |
| ruff + mypy (dev group)                  | Lint, formatting and strict type checks                                             |
| maturin + PyO3 (optional native project) | Build abi3-py312 Rust extension                                                     |
| pdfcraft-cos + pdfcraft-organize         | Native page count/extract/combine                                                   |

All PdfCraft crates and the five hayro/lopdf patches use release v0.13.0 commit
`53199fb4fa36f3c95b539add6218c57aeb2f823c` from `https://github.com/storytold/pdfcraft`.
No path dependencies reference vendor checkouts. The native extension is outside the uv
workspace. CLI binary wheels are separate optional distributions and perform no downloads.
The workspace excludes unpublished binary/native wheels for source development.
The installer uses `--no-config` to honour all dependencies. Each package exposes
an `all` extra; `mcruft[all]` includes the five CLI bundles and PdfCraft native binding.
VectorCraft, DesignCraft and PdfCraft declare their direct `pypdf` imports as package dependencies.

## Documentation build

`src_docs/requirements.in` pins ProperDocs 1.6.7 and MaterialX 10.2.2; the compiled
requirements.txt pins their transitive dependencies. ProperDocs builds Markdown to
static HTML; MaterialX supplies responsive navigation, code copying, dark mode and search.
The documentation environment is separate from runtime dependencies.
