# this_file: packages/mcruft/tests/test_document_adapters.py
"""Check the WordCraft to SoundCraft adapters without any product CLI."""

import json
import zipfile
from pathlib import Path

import mcruft
import pytest
from mcruft import EngineFailed, UnsupportedRoute
from mcruft.engines import document
from mcruft_cadcraft import engine as cadcraft
from mcruft_effectcraft import engine as effectcraft
from mcruft_figcraft import engine as figcraft
from mcruft_gridcraft import engine as gridcraft
from mcruft_lightcraft import engine as lightcraft
from mcruft_soundcraft import engine as soundcraft
from mcruft_wordcraft import engine as wordcraft
from PIL import Image
from pypdf import PdfReader, PdfWriter

FRAMES = [[{"id": 2, "width": 100, "height": 50}], [{"id": 7, "width": 200, "height": 50}]]


def write_pdf(path, *widths):
    with PdfWriter() as writer:
        for width in widths:
            writer.add_blank_page(width, 50)
        writer.write(path)


def write_zip(path):
    with zipfile.ZipFile(path, "w"):
        pass


def answer(args):
    """Act like the CLIs: write what a command would write and return its stdout."""
    args = [str(arg) for arg in args]
    match args:
        case ["info", _, "--json"]:
            return json.dumps({"pages": [{"frames": frames} for frames in FRAMES]})
        case ["export", _, "--node", node, "--out", path]:
            write_pdf(path, {"2": 100, "7": 200}[node])
        case ["run", "--in", _, "--cmd", command]:
            target = json.loads(command.removeprefix("file.exportPdf="))
            assert target["sheets"] == "all"
            write_pdf(target["path"], 100, 200)
        case ["run", _, "--cmd", command]:
            base = Path(json.loads(command.removeprefix("publish "))["path"])
            sheets = [base.with_name(f"{base.stem}-{name}.pdf") for name in ("Model", "Plan")]
            for path, width in zip(sheets, (100, 200), strict=True):
                write_pdf(path, width)
            return json.dumps({"sheets": [{"path": str(path)} for path in sheets]})
        case ["run", "--import", _, "photo.inspect"]:
            return '{"command": "import"}\n{"result": {"width": 100, "height": 50}}'
        case ["render", _, "-o", path, *_]:
            Image.new("RGB", (100, 50), "red").save(path)
        case ["convert", _, path] if path.endswith(".pdf"):
            write_pdf(path, 100, 200)
        case ["--project", _, "info", "--json"]:
            return json.dumps({"activeComp": {"duration": 3}})
        case ["info", _]:
            return json.dumps({"seconds": 2.5})
    return ""


@pytest.fixture
def calls(monkeypatch):
    recorded = []

    def call(args, report=None):
        recorded.append([str(arg) for arg in args])
        return answer(args)

    engines = (wordcraft, gridcraft, figcraft, cadcraft, lightcraft, effectcraft, soundcraft)
    for engine in engines:
        monkeypatch.setattr(engine, "call", call)
        monkeypatch.setattr(engine, "version", lambda: "99.0.0")
    return recorded


PAGED = [(wordcraft, "docx"), (gridcraft, "xlsx"), (figcraft, "fig"), (cadcraft, "dwg")]


@pytest.mark.parametrize("engine, suffix", PAGED)
def test_pages_when_selected_then_order_and_repeats_are_kept(calls, tmp_path, engine, suffix):
    source, dst = tmp_path / f"in.{suffix}", tmp_path / "out.pdf"
    write_zip(source)
    assert engine.inspect(source) == [(100, 50), (200, 50)]
    engine.run("export_pages", source, dst, policy="editable", pages=[1, 0, 1])
    assert [float(p.mediabox.width) for p in PdfReader(dst).pages] == [200, 100, 200]
    engine.run("convert", source, dst, policy="editable")
    assert len(PdfReader(dst).pages) == 2
    with pytest.raises(IndexError):
        engine.run("export_pages", source, dst, policy="editable", pages=[2])
    assert sorted(path.name for path in tmp_path.iterdir()) == [source.name, "out.pdf"]


@pytest.mark.parametrize("engine, suffix", [*PAGED, (lightcraft, "webp")])
def test_png_when_rendered_then_uses_dpi_and_reports_raster(calls, tmp_path, engine, suffix):
    pytest.importorskip("pypdfium2")
    source = tmp_path / f"in.{suffix}"
    write_zip(source)
    report = engine.run(
        "export_pages", source, tmp_path / "p.png", policy="fidelity", pages=[0], dpi=144
    )
    assert report.outputs == [tmp_path / "p-0000.png"] and report.engine == engine.name
    with Image.open(report.outputs[0]) as image:
        assert image.size == (200, 100)
    assert "raster" in [loss.kind for loss in report.losses]


def test_png_route_when_pdfium_is_missing_then_not_declared(monkeypatch):
    monkeypatch.setattr(document.libs_pdfium, "capabilities", list)
    assert not any(capability.dst == "png" for capability in wordcraft.capabilities())


@pytest.mark.parametrize(
    "engine, src, dst, losses",
    [
        (wordcraft, "docx", "md", ["layout"]),
        (wordcraft, "docx", "odt", []),
        (gridcraft, "xlsx", "csv", ["unsupported"]),
        (figcraft, "penpot", "fig", []),
        (cadcraft, "dxf", "dwg", []),
    ],
)
def test_convert_when_not_pdf_then_uses_convert(calls, tmp_path, engine, src, dst, losses):
    source, target = tmp_path / f"in.{src}", tmp_path / f"out.{dst}"
    write_zip(source)
    report = engine.run("convert", source, target, policy="editable")
    assert calls == [["convert", str(source), str(target)]]
    assert [loss.kind for loss in report.losses] == losses


@pytest.mark.parametrize("engine", [wordcraft, figcraft, lightcraft])
def test_inspect_when_format_is_foreign_then_unsupported(engine, tmp_path):
    with pytest.raises(UnsupportedRoute, match="cannot inspect"):
        engine.inspect(tmp_path / "in.xyz")


def test_figcraft_when_no_frames_then_fails(calls, tmp_path, monkeypatch):
    monkeypatch.setattr(figcraft, "top_frames", lambda path: [])
    with pytest.raises(EngineFailed, match="no top-level frames"):
        figcraft.run("convert", tmp_path / "a.fig", tmp_path / "a.pdf", policy="editable")


def test_lightcraft_when_photo_exported_then_both_policies_work(calls, tmp_path, monkeypatch):
    source = tmp_path / "in.tif"
    source.write_bytes(b"photo")
    monkeypatch.setattr(lightcraft, "available", lambda: True)
    doc = mcruft.open(source)
    for policy in ("editable", "fidelity"):
        dst = tmp_path / f"{policy}.pdf"
        assert doc.export(dst, policy=policy).losses == []
        assert mcruft.open(dst).pages[0].size == (100, 50)


def test_lightcraft_when_import_failed_then_engine_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(lightcraft, "call", lambda args: '{"ok": false, "result": null}')
    with pytest.raises(EngineFailed, match="cannot read"):
        lightcraft.inspect(tmp_path / "in.tif")


def test_effectcraft_when_used_then_addresses_the_project(calls, tmp_path, monkeypatch):
    project = tmp_path / "a.ecproj"
    assert effectcraft.probe(project) == ("video", 3)
    effectcraft.run("convert", project, tmp_path / "a.mp4", policy="fidelity")
    assert calls[-1] == ["--project", str(project), "render", "--out", str(tmp_path / "a.mp4")]
    report = effectcraft.run(
        "export_stills", project, tmp_path / "s.png", policy="fidelity", times=[2, 0.5]
    )
    assert report.outputs == [tmp_path / "s-0000.png", tmp_path / "s-0001.png"]
    assert [call[4] for call in calls[-2:]] == ["2", "0.5"]
    monkeypatch.setattr(effectcraft, "call", lambda args: '{"activeComp": null}')
    with pytest.raises(EngineFailed, match="no active composition"):
        effectcraft.probe(project)


def test_soundcraft_when_used_then_probes_and_converts(calls, tmp_path):
    source, target = tmp_path / "a.mp3", tmp_path / "a.flac"
    assert soundcraft.probe(source) == ("audio", 2.5)
    soundcraft.run("convert", source, target, policy="fidelity")
    assert calls[-1] == ["convert", str(source), str(target)]


def test_gridcraft_when_workbook_is_junk_then_engine_failed(calls, tmp_path):
    source = tmp_path / "in.xlsx"
    source.write_text("nope")
    with pytest.raises(EngineFailed, match="not an XLSX"):
        gridcraft.inspect(source)
    with pytest.raises(EngineFailed, match="not an XLSX"):
        gridcraft.run("convert", source, tmp_path / "out.csv", policy="editable")


@pytest.mark.parametrize("suffix, losses", [("tif", ["unsupported"]), ("dng", [])])
def test_lightcraft_when_file_has_more_images_then_reports_it(calls, tmp_path, suffix, losses):
    source = tmp_path / f"in.{suffix}"
    image = Image.new("RGB", (10, 10))
    image.save(source, format="TIFF", save_all=True, append_images=[image])
    report = lightcraft.run("convert", source, tmp_path / "out.pdf", policy="fidelity")
    assert [loss.kind for loss in report.losses] == losses


def test_lightcraft_when_tiff_has_thumbnail_then_it_is_not_counted(calls, tmp_path):
    source, thumbnail = tmp_path / "in.tif", Image.new("RGB", (5, 5))
    thumbnail.encoderinfo = {"tiffinfo": {254: 1}}
    Image.new("RGB", (10, 10)).save(source, save_all=True, append_images=[thumbnail])
    with Image.open(source) as image:
        image.seek(1)
        assert image.tag_v2[254] == 1
    assert lightcraft.run("convert", source, tmp_path / "o.pdf", policy="fidelity").losses == []
