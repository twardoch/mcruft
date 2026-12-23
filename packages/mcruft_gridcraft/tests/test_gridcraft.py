# this_file: packages/mcruft_gridcraft/tests/test_gridcraft.py
"""Check the gridcraft routes with the real CLI."""

import mcruft
import pytest
from mcruft.engines.cli import run_cli
from mcruft_gridcraft import engine
from PIL import Image
from pypdf import PdfReader

pytestmark = pytest.mark.skipif(not engine.available(), reason="gridcraft-cli not installed")


def test_workbook_when_exported_then_every_sheet_becomes_pages(tmp_path):
    source = tmp_path / "in.xlsx"
    commands = [
        'cell.set={"cell":"A1","input":"Alpha"}',
        "home.insertSheet",
        'cell.set={"cell":"A1","input":"Bravo"}',
    ]
    run_cli([engine.binary(), "run", *[a for c in commands for a in ("--cmd", c)], "--out", source])
    doc = mcruft.open(source)
    assert len(doc.pages) == 2
    dst = tmp_path / "out.pdf"
    doc.export(dst, policy="editable")
    assert {p.extract_text().strip() for p in PdfReader(dst).pages} == {"Alpha", "Bravo"}
    (png,) = doc.export(tmp_path / "out.png", policy="fidelity", pages=[1], dpi=72).outputs
    with Image.open(png) as image:
        assert image.size == pytest.approx(doc.pages[1].size, abs=1)
    report = mcruft.convert_editable(source, tmp_path / "out.csv")
    text = (tmp_path / "out.csv").read_text()
    assert ("Alpha" in text) != ("Bravo" in text), "CSV holds one sheet"
    assert [loss.kind for loss in report.losses] == ["unsupported"]
