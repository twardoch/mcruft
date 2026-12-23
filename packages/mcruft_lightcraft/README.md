# mcruft-lightcraft

The LightCraft engine for [mcruft](https://code.twardoch.com/mcruft/): it develops DNG raw files and
reads TIFF, WebP and AVIF photos, each as one page.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-lightcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_lightcraft"
```

It needs `lightcraft-cli` on `PATH`, or its location in `MCRUFT_LIGHTCRAFT_CLI`.
