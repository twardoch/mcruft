# mcruft-gridcraft

The GridCraft engine for [mcruft](https://code.twardoch.com/mcruft/): it adds the printed pages of
XLSX workbooks to documents and exports the active sheet as CSV.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-gridcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_gridcraft"
```

It needs `gridcraft-cli` on `PATH`, or its location in `MCRUFT_GRIDCRAFT_CLI`.
