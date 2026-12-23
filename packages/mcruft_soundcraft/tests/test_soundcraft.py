# this_file: packages/mcruft_soundcraft/tests/test_soundcraft.py
"""Check the soundcraft routes with the real CLI."""

import wave

import mcruft
import pytest
from mcruft_soundcraft import WRITABLE, engine

pytestmark = pytest.mark.skipif(not engine.available(), reason="soundcraft-cli not installed")


def test_audio_when_converted_through_every_format_then_duration_is_kept(tmp_path):
    source, samples = tmp_path / "in.wav", bytes(range(200)) * 40
    with wave.open(str(source), "wb") as stream:
        stream.setparams((1, 2, 8000, 4000, "NONE", ""))
        stream.writeframes(samples)
    for suffix in ("flac", "aiff", "wav"):
        assert suffix in WRITABLE
        dst = tmp_path / f"out.{suffix}"
        mcruft.convert_fidelity(source, dst)
        assert engine.probe(dst) == ("audio", pytest.approx(0.5))
        source = dst
    with wave.open(str(source)) as stream:
        # Output is 24-bit: each 16-bit sample gains a zero low byte.
        assert stream.getsampwidth() == 3
        widened = b"".join(b"\0" + samples[i : i + 2] for i in range(0, len(samples), 2))
        assert stream.readframes(4000) == widened, "conversion must be lossless"
