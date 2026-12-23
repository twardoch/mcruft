# this_file: packages/mcruft_cadcraft/tests/test_cadcraft.py
"""Check the cadcraft routes with the real CLI."""

import mcruft
import pytest
from mcruft.engines.cli import run_cli
from mcruft_cadcraft import engine
from pypdf import PdfReader

pytestmark = pytest.mark.skipif(not engine.available(), reason="cadcraft-cli not installed")


@pytest.mark.parametrize("suffix", ["dxf", "dwg"])
def test_drawing_when_opened_then_model_and_layouts_are_pages(tmp_path, suffix):
    source = tmp_path / "in.dxf"
    commands = [
        'line {"points":[[0,0],[200,100]]}',
        'layout.new {"name":"Plan"}',
        'layout.set {"name":"Plan"}',
        'pagesetup {"layout":"Plan","paper":"A4","landscape":false}',
    ]
    run_cli(
        [
            engine.binary(),
            "run",
            "--metric",
            *[a for c in commands for a in ("--cmd", c)],
            "--save",
            source,
        ]
    )
    if suffix == "dwg":
        mcruft.convert_editable(source, tmp_path / "in.dwg")
        source = tmp_path / "in.dwg"
    doc = mcruft.open(source)
    assert len(doc.pages) >= 2
    assert doc.pages[-1].size == pytest.approx((595.28, 841.89), abs=0.1)
    dst = tmp_path / "out.pdf"
    report = doc.export(dst, policy="editable", pages=[len(doc.pages) - 1, 0])
    assert float(PdfReader(dst).pages[0].mediabox.width) == pytest.approx(595.28, abs=0.1)
    assert ("fonts", 0) in [(loss.kind, loss.page) for loss in report.losses]
