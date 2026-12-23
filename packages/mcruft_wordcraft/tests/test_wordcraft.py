# this_file: packages/mcruft_wordcraft/tests/test_wordcraft.py
"""Check the wordcraft routes with the real CLI."""

import mcruft
import pytest
from mcruft.engines.cli import run_cli
from mcruft_wordcraft import SOURCES, engine
from pypdf import PdfReader

pytestmark = pytest.mark.skipif(not engine.available(), reason="wordcraft-cli not installed")


@pytest.fixture
def docx(tmp_path):
    path = tmp_path / "in.docx"
    commands = [
        'text.insert={"text":"Alpha"}',
        'layout.break={"kind":"nextPage"}',
        'layout.orientation={"value":"landscape"}',
        'text.insert={"text":"Bravo"}',
    ]
    run_cli([engine.binary(), "run", *[a for c in commands for a in ("--cmd", c)], "--save", path])
    return path


@pytest.mark.parametrize("suffix", SOURCES)
def test_export_when_pages_selected_then_order_repeats_and_text_survive(docx, tmp_path, suffix):
    source = docx
    if suffix != "docx":
        source = tmp_path / f"in.{suffix}"
        assert mcruft.convert_editable(docx, source).losses == []
    doc = mcruft.open(source)
    (w0, h0), (w1, h1) = (page.size for page in doc.pages)
    assert w0 < h0 and w1 > h1, "the second page is landscape"
    dst = tmp_path / "out.pdf"
    doc.export(dst, policy="editable", pages=[1, 0, 1])
    assert [p.extract_text().strip() for p in PdfReader(dst).pages] == ["Bravo", "Alpha", "Bravo"]
    doc.export(dst, policy="fidelity", pages=[0])
    assert PdfReader(dst).pages[0].extract_text() == ""


@pytest.mark.parametrize("suffix", ["html", "md", "txt"])
def test_convert_when_text_format_then_keeps_words(docx, tmp_path, suffix):
    dst = tmp_path / f"out.{suffix}"
    report = mcruft.convert_editable(docx, dst)
    assert [loss.kind for loss in report.losses] == ([] if suffix == "html" else ["layout"])
    assert "Alpha" in dst.read_text() and "Bravo" in dst.read_text()
