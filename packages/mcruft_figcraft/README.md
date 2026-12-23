# mcruft-figcraft

The FigCraft engine for [mcruft](https://code.twardoch.com/mcruft/): every top-level frame of a
FigCraft, .fig or Penpot file becomes a page. It also converts between those formats.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-figcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_figcraft"
```

It needs `figcraft-cli` on `PATH`, or its location in `MCRUFT_FIGCRAFT_CLI`.
