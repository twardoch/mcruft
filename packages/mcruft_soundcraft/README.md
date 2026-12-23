# mcruft-soundcraft

The SoundCraft engine for [mcruft](https://code.twardoch.com/mcruft/): it reads the duration of
audio files and converts them to WAV, AIFF or FLAC.

It is not on PyPI yet. Install it from the repository:

```bash
uv pip install "mcruft-soundcraft @ git+https://github.com/twardoch/mcruft#subdirectory=packages/mcruft_soundcraft"
```

It needs `soundcraft-cli` on `PATH`, or its location in `MCRUFT_SOUNDCRAFT_CLI`.
