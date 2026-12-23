# this_file: packages/mcruft/tests/test_loss_pages.py
"""Check that export losses name the exported page they affect."""

import mcruft
import pytest
from mcruft.engines import registry
from pypdf import PdfReader, PdfWriter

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


def test_pdf_export_when_combining_drops_embedded_document_then_reports_loss(isolated, tmp_path):
    doc = document(tmp_path)
    engine = registry.route("export_pages", "one", "pdf", "editable")[0]

    def embed(op, src, dst, **opts):
        with PdfWriter() as writer:
            writer.add_blank_page(100, 200)
            writer.add_attachment("art.one", b"native")
            writer.write(dst)
        return mcruft.Report(op, "editable", "fake", "1", [dst])

    engine.run = embed
    alone, mixed = tmp_path / "alone.pdf", tmp_path / "mixed.pdf"
    assert doc.export(alone, policy="editable", pages=[2]).losses == []
    assert list(PdfReader(alone).attachments) == ["art.one"]
    report = doc.export(mixed, policy="editable", pages=[0, 2])
    assert list(PdfReader(mixed).attachments) == []
    assert [loss.detail for loss in report.losses] == ["embedded native document dropped"]


@pytest.mark.parametrize("pages, policy", [([0, 2, 3], "editable"), ([2, 3], "fidelity")])
def test_pdf_export_when_a_part_is_short_then_keeps_destination(isolated, tmp_path, pages, policy):
    doc = document(tmp_path)
    engine = registry.route("export_pages", "one", "pdf", "editable")[0]

    def drop_page(op, src, dst, **opts):
        with PdfWriter() as writer:
            writer.add_blank_page(100, 200)
            writer.write(dst)
        return mcruft.Report(op, "editable", "fake", "1", [dst])

    engine.run = drop_page
    dst = tmp_path / "out.pdf"
    dst.write_text("previous export")
    with pytest.raises(mcruft.EngineFailed, match="fake wrote 1 pages instead of 2"):
        doc.export(dst, policy=policy, pages=pages)
    assert dst.read_text() == "previous export"


def test_pdf_export_when_outline_pass_drops_a_page_then_keeps_destination(isolated, tmp_path):
    doc = document(tmp_path)
    engine = registry.route("outline_text", "pdf", "pdf", "fidelity")[0]
    original = engine.run

    def drop_page(op, src, dst, **opts):
        report = original(op, src, dst, **opts)
        if op == "outline_text":
            with PdfWriter() as writer:
                writer.add_blank_page(100, 200)
                writer.write(dst)
        return report

    engine.run = drop_page
    dst = tmp_path / "out.pdf"
    dst.write_text("previous export")
    with pytest.raises(mcruft.EngineFailed, match="fake wrote 1 pages instead of 2"):
        doc.export(dst, policy="fidelity", pages=[2, 3])
    assert dst.read_text() == "previous export"
