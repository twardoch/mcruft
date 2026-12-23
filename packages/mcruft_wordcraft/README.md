# mcruft-wordcraft

The WordCraft engine for [mcruft](https://code.twardoch.com/mcruft/): it adds DOCX, ODT and RTF
pages to documents and converts between those formats, HTML, Markdown and text.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-wordcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_wordcraft"
```

It needs `wordcraft-cli` on `PATH`, or its location in `MCRUFT_WORDCRAFT_CLI`.
