# this_file: packages/mcruft/tests/test_adapter_commands.py
"""Check the exact CLI commands each adapter issues, without any product CLI installed.

The per-product suites run the real binaries and are skipped where those are missing (CI).
"""

import json
import shlex

import pytest
from mcruft import EngineFailed, EngineUnavailable, UnsupportedRoute
from mcruft.engines import cli
from mcruft_deckcraft import engine as deckcraft
from mcruft_designcraft import engine as designcraft
from mcruft_pdfcraft import engine as pdfcraft
from mcruft_photocraft import engine as photocraft
from mcruft_vectorcraft import engine as vectorcraft
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject


def write_pdf(path, widths):
    with PdfWriter() as writer:
        for width in widths:
            writer.add_blank_page(width, 50)
        writer.write(path)


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    """Replace every product CLI; `replies` maps an argument to stdout or to a callable."""

    class FakeCli:
        def __init__(self):
            self.replies = {"--version": "tool 99.0.0"}
            self.calls = []

        def commands(self):
            return [c for c in self.calls if c[0] not in ("--version", "--help", "info")]

    fake = FakeCli()
    binary = tmp_path / "fake-cli"
    binary.write_text("")
    binary.chmod(0o755)
    for product in ("DECKCRAFT", "DESIGNCRAFT", "PDFCRAFT", "PHOTOCRAFT", "VECTORCRAFT"):
        monkeypatch.setenv(f"MCRUFT_{product}_CLI", str(binary))

    def run_cli(argv, timeout=600):
        args = [str(arg) for arg in argv[1:]]
        fake.calls.append(args)
        reply = next((value for key, value in fake.replies.items() if key in args), "{}")
        stdout = reply(args) if callable(reply) else reply
        return cli.subprocess.CompletedProcess(args, 0, stdout, "warning: from stderr\nprogress")

    monkeypatch.setattr(cli, "run_cli", run_cli)
    return fake


def test_call_when_output_is_mixed_then_collects_all_warnings(fake_cli, tmp_path):
    fake_cli.replies["convert"] = 'progress 50%\n{"result": [{"importWarnings": ["nested"]}]}\n7'
    report = photocraft.run("convert", tmp_path / "a.png", tmp_path / "a.psd", policy="editable")
    assert report.warnings == ["nested", "from stderr"]
    assert report.engine_version == "99.0.0"


def test_report_when_cli_is_old_then_warns(fake_cli, tmp_path):
    fake_cli.replies["--version"] = "photocraft-cli 0.9.0-beta.1"
    report = photocraft.report("convert", "editable")
    assert report.warnings == ["photocraft 0.9.0-beta.1 is older than 0.15.1"]


@pytest.mark.parametrize("engine", [deckcraft, designcraft, photocraft, vectorcraft])
def test_inspect_when_format_is_foreign_then_unsupported(engine, tmp_path):
    with pytest.raises(UnsupportedRoute, match="cannot inspect"):
        engine.inspect(tmp_path / "file.xyz")


def test_cli_engine_when_route_undeclared_or_binary_missing_then_raises(tmp_path, monkeypatch):
    with pytest.raises(UnsupportedRoute):
        photocraft.run("convert", tmp_path / "a.png", tmp_path / "a.xyz", policy="editable")
    monkeypatch.setenv("MCRUFT_PHOTOCRAFT_CLI", str(tmp_path / "absent"))
    with pytest.raises(EngineUnavailable, match="photocraft-cli"):
        photocraft.call(["info"])


def test_photocraft_when_inspecting_then_applies_resolution(fake_cli, tmp_path):
    fake_cli.replies["info"] = json.dumps({"width": 300, "height": 600, "resolution": 150})
    assert photocraft.inspect(tmp_path / "a.psd") == [(144, 288)]
    fake_cli.replies["info"] = json.dumps({"width": 1, "height": 1, "resolution": 0})
    with pytest.raises(ValueError, match="DPI must be positive"):
        photocraft.inspect(tmp_path / "a.psd")


def test_photocraft_when_flattening_then_reports_loss(fake_cli, tmp_path):
    src, dst = tmp_path / "a.psd", tmp_path / "a.png"
    report = photocraft.run("convert", src, dst, policy="fidelity")
    assert [loss.kind for loss in report.losses] == ["effects"]
    assert fake_cli.commands() == [["convert", str(src), str(dst)]]


def test_deckcraft_when_inspecting_then_repeats_slide_size(fake_cli, tmp_path):
    fake_cli.replies["info"] = json.dumps({"slideSize": [960, 540], "slides": [{}, {}]})
    assert deckcraft.inspect(tmp_path / "a.deckcraft") == [(960.0, 540.0)] * 2


def test_deckcraft_when_building_deck_then_places_full_bleed_images(fake_cli, tmp_path):
    images = [tmp_path / "1.png", tmp_path / "2.png"]
    dst = tmp_path / "deck.pptx"
    report = deckcraft.run(
        "build_deck", images[0], dst, policy="fidelity", images=images, size=(100, 50)
    )
    (command,) = fake_cli.commands()
    assert command[:3] == ["run", "--cmd", 'design.slideSize={"w": 100, "h": 50}']
    pictures = [json.loads(a.split("=", 1)[1]) for a in command if a.startswith("insert.picture=")]
    assert pictures == [{"path": str(p), "rect": [0, 0, 100, 50]} for p in images]
    # The new deck starts with one slide of its own, which must go.
    assert command[-4:] == ["--cmd", 'slide.delete={"index":0}', "--save", str(dst)]
    assert [loss.detail for loss in report.losses] == ["slides are images"]


@pytest.mark.parametrize("size", [(0, 50), (float("nan"), 50), (100, float("inf"))])
def test_deckcraft_when_slide_size_invalid_then_raises(fake_cli, tmp_path, size):
    src = tmp_path / "1.png"
    with pytest.raises(ValueError, match="finite and positive"):
        deckcraft.run(
            "build_deck", src, tmp_path / "d.pptx", policy="fidelity", images=[src], size=size
        )


def test_deckcraft_when_exporting_pages_then_uses_zero_based_slides(fake_cli, tmp_path):
    fake_cli.replies["info"] = json.dumps({"slides": [{}, {}, {}]})
    src = tmp_path / "a.pptx"
    report = deckcraft.run(
        "export_pages", src, tmp_path / "p.png", policy="fidelity", pages=[2, 0], dpi=144
    )
    assert report.outputs == [tmp_path / "p-0002.png", tmp_path / "p-0000.png"]
    assert [c[2:6] for c in fake_cli.commands()] == [
        ["--slide", "2", "--scale", "2.0"],
        ["--slide", "0", "--scale", "2.0"],
    ]
    fake_cli.calls.clear()
    report = deckcraft.run(
        "export_pages", src, tmp_path / "p.pdf", policy="editable", pages=[2, 0, 2]
    )
    assert json.loads(fake_cli.commands()[0][-1]) == {"slides": [2, 0, 2]}
    assert [loss.detail for loss in report.losses] == ["slide art rasterised"]


def test_deckcraft_when_converting_then_passes_paths(fake_cli, tmp_path):
    src, dst = tmp_path / "a.pptx", tmp_path / "a.deckcraft"
    assert deckcraft.run("convert", src, dst, policy="editable").losses == []
    assert fake_cli.commands() == [["convert", str(src), str(dst)]]


def test_pdfcraft_when_exporting_then_uses_one_based_pages(fake_cli, pdf, tmp_path):
    out = tmp_path / "out.pdf"
    pdfcraft.run("export_pages", pdf, out, policy="editable", pages=[1, 0])
    report = pdfcraft.run(
        "export_pages", pdf, tmp_path / "p.png", policy="fidelity", pages=[1], dpi=72
    )
    page = tmp_path / "p-0001.png"
    assert fake_cli.commands() == [
        ["extract", str(pdf), "--pages", "2,1", "--out", str(out)],
        ["render", str(pdf), "--page", "2", "--dpi", "72", "--out", str(page)],
    ]
    assert report.outputs == [page]


SPREADS = {
    "spreads": [
        {"pages": [{"index": 1, "bounds": [100, 0, 300, 50]}]},
        {"pages": [{"index": 0, "bounds": [0, 0, 100, 50]}]},
    ]
}


def test_designcraft_when_inspecting_then_orders_pages_across_spreads(fake_cli, tmp_path):
    fake_cli.replies["document.inspect"] = json.dumps(SPREADS)
    assert designcraft.inspect(tmp_path / "a.idml") == [(100, 50), (200, 50)]


def test_designcraft_when_exporting_png_then_removes_bleed(fake_cli, tmp_path):
    fake_cli.replies["document.inspect"] = json.dumps(SPREADS)
    report = designcraft.run(
        "export_pages", tmp_path / "a.idml", tmp_path / "p.png", policy="fidelity", dpi=72
    )
    assert report.outputs == [tmp_path / "p-0000.png", tmp_path / "p-0001.png"]
    exports = [c for c in fake_cli.commands() if "--export" in c]
    assert all('layout.documentSetup={"bleed":0}' in c for c in exports)
    assert [c[c.index("--page") + 1] for c in exports] == ["0", "1"]


@pytest.mark.parametrize("pages, widths", [([1, 0], [200, 100]), ([1, 0, 1], [200, 100, 200])])
def test_designcraft_when_cli_drops_duplicate_pages_then_restores_them(
    fake_cli, tmp_path, pages, widths
):
    def export(args):
        selected = json.loads(args[args.index("--pdf-options") + 1])["pages"]
        assert len(set(selected)) == len(selected), "The CLI must never see duplicates"
        write_pdf(args[args.index("--export") + 1], [{1: 100, 2: 200}[n] for n in selected])
        return "{}"

    fake_cli.replies |= {"document.inspect": json.dumps(SPREADS), "--export": export}
    dst = tmp_path / "out.pdf"
    designcraft.run("export_pages", tmp_path / "a.idml", dst, policy="editable", pages=pages)
    assert [float(p.mediabox.width) for p in PdfReader(dst).pages] == widths


def test_designcraft_when_converting_then_exports_whole_file(fake_cli, tmp_path):
    src, dst = tmp_path / "a.idml", tmp_path / "a.pdf"
    designcraft.run("convert", src, dst, policy="editable")
    assert fake_cli.commands() == [["run", "--in", str(src), "--export", str(dst)]]


ARTBOARDS = json.dumps({"artboards": [{"rect": [0, 0, 96, 48]}, {"rect": [96, 0, 144, 72]}]})


def test_vectorcraft_when_inspecting_then_reads_width_and_height(fake_cli, tmp_path):
    fake_cli.replies["info"] = ARTBOARDS
    assert vectorcraft.inspect(tmp_path / "a.ai") == [(96, 48), (144, 72)]


@pytest.mark.parametrize("supported", [False, True])
def test_vectorcraft_when_editable_pdf_then_requests_native_data_if_supported(
    fake_cli, tmp_path, supported
):
    fake_cli.replies["--help"] = "convert IN OUT" + " [--preserve-editing]" * supported
    src, dst = tmp_path / "a.svg", tmp_path / "a.pdf"
    write_pdf(dst, [50])
    vectorcraft.run("convert", src, dst, policy="editable")
    vectorcraft.run("convert", src, tmp_path / "a.ai", policy="editable")
    vectorcraft.run("outline_text", src, dst, policy="fidelity")
    editable, other, outline = fake_cli.commands()
    assert editable == ["convert", str(src), str(dst)] + ["--preserve-editing"] * supported
    assert "--preserve-editing" not in other + outline


@pytest.mark.parametrize("embedded", [False, True])
def test_vectorcraft_when_outlining_then_reports_loss_and_embedded_copy(
    fake_cli, tmp_path, embedded
):
    def outline(args):
        with PdfWriter() as writer:
            writer.add_blank_page(50, 50)
            if embedded:
                writer.add_attachment("copy.vectorcraft", b"native")
            writer.write(args[-1])
        return "{}"

    fake_cli.replies["type.createOutlines"] = outline
    write_pdf(tmp_path / "a.pdf", [50])
    report = vectorcraft.run(
        "outline_text", tmp_path / "a.pdf", tmp_path / "b.pdf", policy="fidelity"
    )
    assert [loss.kind for loss in report.losses] == ["layout"]
    assert "type.createOutlines" in fake_cli.commands()[0]
    assert any("editable VectorCraft copy" in warning for warning in report.warnings) is embedded


@pytest.mark.parametrize("target", ["b.pdf", "b.svg"])
@pytest.mark.parametrize("reason", ["nothing selected", "Create Outlines: select text objects"])
def test_vectorcraft_when_nothing_to_outline_then_keeps_document(
    fake_cli, tmp_path, target, reason
):
    def refuse(args):
        raise EngineFailed(f"{shlex.join(args)}\nstep 1 (type.createOutlines): {reason}")

    def export(args):
        (tmp_path / target).write_text('<svg xmlns="http://www.w3.org/2000/svg"><text/></svg>')
        return "{}"

    fake_cli.replies |= {"type.createOutlines": refuse, "--export": export}
    src, dst = tmp_path / "a.pdf", tmp_path / target
    write_pdf(src, [50])
    report = vectorcraft.run("outline_text", src, dst, policy="fidelity")
    assert "no selectable text to outline" in report.warnings
    if target == "b.pdf":
        assert dst.read_bytes() == src.read_bytes() and report.losses == []
    else:
        assert fake_cli.commands()[-1] == ["run", "--in", str(src), "--export", str(dst)]
        assert [loss.kind for loss in report.losses] == ["fonts", "layout"]


def test_vectorcraft_when_outlining_fails_otherwise_then_error_propagates(fake_cli, tmp_path):
    def crash(args):
        raise EngineFailed("nothing selected.pdf: cannot open file")

    fake_cli.replies["type.createOutlines"] = crash
    with pytest.raises(EngineFailed, match="cannot open file"):
        vectorcraft.run("outline_text", tmp_path / "a.pdf", tmp_path / "b.pdf", policy="fidelity")


@pytest.mark.parametrize(
    "pages, selection", [([1], ["--artboard", "1"]), ([1, 0], ["--range", "2,1"])]
)
def test_vectorcraft_when_pages_unique_then_exports_once(fake_cli, tmp_path, pages, selection):
    fake_cli.replies["info"] = ARTBOARDS
    src, dst = tmp_path / "a.ai", tmp_path / "a.pdf"
    vectorcraft.run("export_pages", src, dst, policy="editable", pages=pages)
    assert fake_cli.commands() == [["convert", str(src), str(dst), *selection]]


def test_vectorcraft_when_pages_repeat_then_joins_single_exports(fake_cli, tmp_path):
    def convert(args):
        write_pdf(args[2], [[96, 144][int(args[args.index("--artboard") + 1])]])
        return "{}"

    fake_cli.replies |= {"info": ARTBOARDS, "convert": convert}
    dst = tmp_path / "out.pdf"
    fake_cli.replies["--help"] = "--preserve-editing"
    report = vectorcraft.run(
        "export_pages", tmp_path / "a.ai", dst, policy="editable", pages=[1, 0, 1]
    )
    assert not any("--preserve-editing" in command for command in fake_cli.commands())
    assert "repeated pages: native document not embedded" in report.warnings
    assert [float(p.mediabox.width) for p in PdfReader(dst).pages] == [144, 96, 144]


def test_vectorcraft_when_png_then_scales_and_reports_raster_loss(fake_cli, tmp_path):
    fake_cli.replies["info"] = ARTBOARDS
    src = tmp_path / "a.ai"
    report = vectorcraft.run("export_pages", src, tmp_path / "p.png", policy="fidelity", dpi=144)
    assert report.outputs == [tmp_path / "p-0000.png", tmp_path / "p-0001.png"]
    assert [loss.kind for loss in report.losses] == ["raster"]
    fake_cli.calls.clear()
    svg, png = tmp_path / "a.svg", tmp_path / "a.png"
    report = vectorcraft.run("convert", svg, png, policy="fidelity", dpi=36)
    assert fake_cli.commands() == [["convert", str(svg), str(png), "--scale", "0.5"]]
    assert [loss.kind for loss in report.losses] == ["raster"]


def test_parse_version_when_absent_then_fails():
    with pytest.raises(EngineFailed, match="No version number"):
        cli.parse_version("usage: tool")


def test_vectorcraft_when_layered_pdf_is_outlined_then_reports_dropped_layers(fake_cli, tmp_path):
    src, dst = tmp_path / "a.pdf", tmp_path / "b.pdf"
    writer = PdfWriter()
    writer.add_blank_page(50, 50)
    layers = DictionaryObject({NameObject("/OCGs"): ArrayObject()})
    writer.root_object[NameObject("/OCProperties")] = layers
    writer.write(src)
    write_pdf(dst, [50])
    report = vectorcraft.run("outline_text", src, dst, policy="fidelity")
    assert [loss.kind for loss in report.losses] == ["unsupported", "layout"]
