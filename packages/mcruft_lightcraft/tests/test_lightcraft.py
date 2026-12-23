# this_file: packages/mcruft_lightcraft/tests/test_lightcraft.py
"""Check the lightcraft routes with the real CLI."""

import mcruft
import pytest
from mcruft import EngineFailed
from mcruft.engines.cli import run_cli
from mcruft_lightcraft import engine
from PIL import Image

pytestmark = pytest.mark.skipif(not engine.available(), reason="lightcraft-cli not installed")


@pytest.mark.parametrize("suffix", ["tif", "webp"])
@pytest.mark.parametrize("policy", ["editable", "fidelity"])
def test_photo_when_exported_then_is_one_page_of_its_own_size(tmp_path, suffix, policy):
    source = tmp_path / f"in.{suffix}"
    image = Image.new("RGB", (120, 80), "blue")
    image.paste("red", (0, 0, 60, 80))
    image.save(source)
    doc = mcruft.open(source)
    assert [page.size for page in doc.pages] == [(120, 80)]
    dst = tmp_path / "out.pdf"
    doc.export(dst, policy=policy)
    assert mcruft.open(dst).pages[0].size == (120, 80)
    doc.pages[0].render(tmp_path / "out.png", dpi=144)
    with Image.open(tmp_path / "out.png") as rendered:
        assert rendered.size == (240, 160)
        left, right = (rendered.convert("RGB").getpixel((x, 80)) for x in (40, 200))
    assert left[0] > 200 and left[2] < 60, "left half is red"
    assert right[2] > 200 and right[0] < 60, "right half is blue"


def test_photo_when_rotated_by_metadata_then_page_and_pdf_agree(tmp_path):
    source, exif = tmp_path / "in.tif", Image.Exif()
    exif[274] = 6
    Image.new("RGB", (120, 80)).save(source, exif=exif)
    doc = mcruft.open(source)
    doc.export(tmp_path / "out.pdf", policy="fidelity")
    assert doc.pages[0].size == mcruft.open(tmp_path / "out.pdf").pages[0].size == (80, 120)


def test_raw_photo_when_opened_then_develops_it(tmp_path):
    run_cli([engine.binary(), "synth-merge", "hdr", "-o", tmp_path])
    raw = min(tmp_path.glob("*.dng"))
    doc = mcruft.open(raw)
    doc.export(tmp_path / "out.pdf", policy="fidelity")
    assert mcruft.open(tmp_path / "out.pdf").pages[0].size == pytest.approx(
        doc.pages[0].size, abs=1
    )


def test_inspect_when_file_is_broken_then_engine_failed(tmp_path):
    (tmp_path / "in.tif").write_bytes(b"not a photo")
    with pytest.raises(EngineFailed):
        mcruft.open(tmp_path / "in.tif")
