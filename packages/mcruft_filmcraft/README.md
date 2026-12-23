# mcruft-filmcraft

The FilmCraft engine for [mcruft](https://code.twardoch.com/mcruft/): it reads video and audio
durations, turns video stills into pages, and turns pages into a video.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-filmcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_filmcraft"
```

It needs `filmcraft-cli` on `PATH`, or its location in `MCRUFT_FILMCRAFT_CLI`.
