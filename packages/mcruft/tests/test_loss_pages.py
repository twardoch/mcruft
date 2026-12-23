# this_file: packages/mcruft/tests/test_loss_pages.py
"""Check that export losses name the exported page they affect."""

import mcruft
from mcruft.engines import registry
from pypdf import PdfWriter

from .fakes import Fake


def source(path):
    with PdfWriter() as writer:
        writer.add_blank_page(100, 200)
        writer.add_blank_page(100, 200)
        writer.write(path)
    return path


def document(tmp_path):
    fake = Fake(
        ("inspect", "one", "one", "editable"),
        ("export_pages", "one", "pdf", "editable"),
        ("export_pages", "one", "png", "fidelity"),
        ("outline_text", "pdf", "pdf", "fidelity"),
    )
    fake.inspect = lambda path: [(100, 200)] * 2
    registry.register(fake)
    doc = mcruft.new()
    doc.add_file(source(tmp_path / "plain.pdf"))
    doc.add_file(source(tmp_path / "art.one"))
    return doc


def test_pdf_export_when_assets_mixed_then_losses_name_pages(isolated, tmp_path):
    # Order: plain, art (two pages), plain, then an outline pass over the whole result.
    report = document(tmp_path).export(
        tmp_path / "out.pdf", policy="fidelity", pages=[0, 2, 3, 1], fonts="outline"
    )
    assert [(loss.detail, loss.page) for loss in report.losses] == [
        ("export_pages", 1),
        ("export_pages", 2),
        ("outline_text", None),
    ]


def test_png_export_when_pages_selected_then_losses_match_file_numbers(isolated, tmp_path):
    report = document(tmp_path).export(tmp_path / "out.png", policy="fidelity", pages=[3, 2])
    assert [loss.page for loss in report.losses] == [0, 1]
    assert [path.name for path in report.outputs] == ["out-0000.png", "out-0001.png"]
