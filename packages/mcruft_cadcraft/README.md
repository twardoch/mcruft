# mcruft-cadcraft

The CADCraft engine for [mcruft](https://code.twardoch.com/mcruft/): the model space and every layout
of a DXF or DWG drawing become pages. It also converts between DXF and DWG.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-cadcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_cadcraft"
```

It needs `cadcraft-cli` on `PATH`, or its location in `MCRUFT_CADCRAFT_CLI`.
