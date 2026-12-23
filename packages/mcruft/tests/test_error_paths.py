# this_file: packages/mcruft/tests/test_error_paths.py
"""Failures must be specific, and must leave documents and packages intact."""

import asyncio
import importlib.util
import json
import subprocess
import zipfile
from pathlib import Path
from typing import get_type_hints

import mcruft
import pytest
from mcruft import EngineFailed, EngineUnavailable, PackageError, UnsupportedRoute
from mcruft.engines import cli, registry
from mcruft.engines.lib import engine as lib
from mcruft.engines.lib import svg_size
from mcruft.mcp import McpSession
from mcruft.model import Asset, Media, Page
from mcruft.page_ops import run
from mcruft_photocraft import engine as photocraft
from PIL import Image
from pptx import Presentation
from pypdf import PdfWriter

from .fakes import Fake


def test_engine_defaults_when_not_overridden_then_absent_and_unsupported(tmp_path):
    engine = mcruft.Engine()
    engine.name = "bare"
    assert (engine.available(), engine.version(), engine.capabilities()) == (False, None, [])
    with pytest.raises(UnsupportedRoute, match="bare: convert"):
        engine.run("convert", tmp_path, tmp_path, policy="editable")


def test_route_when_policy_unknown_then_unsupported():
    with pytest.raises(UnsupportedRoute, match="Unknown policy"):
        registry.route("convert", "pdf", "png", "balanced")


def test_run_cli_when_stderr_is_bytes_then_decodes(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 1, stderr=b"partial \xff")

    monkeypatch.setattr(cli.subprocess, "run", timeout)
    with pytest.raises(EngineFailed, match="partial \ufffd"):
        cli.run_cli(["tool"])


def test_binary_when_bundle_has_missing_dependency_then_propagates(monkeypatch):
    def broken(name):
        raise ModuleNotFoundError("No module named 'other'", name="other")

    monkeypatch.delenv("MCRUFT_PHOTOCRAFT_CLI", raising=False)
    monkeypatch.setattr(cli.importlib, "import_module", broken)
    with pytest.raises(ModuleNotFoundError, match="other"):
        photocraft.binary()


def test_cli_session_when_binary_present_or_missing(monkeypatch, tmp_path):
    opened = []

    async def fake_open(self, *args):
        opened.append(args)
        return self

    monkeypatch.setattr(McpSession, "open", fake_open)
    binary = tmp_path / "photocraft-cli"
    monkeypatch.setenv("MCRUFT_PHOTOCRAFT_CLI", str(binary))
    with pytest.raises(EngineUnavailable):
        asyncio.run(photocraft.session(tmp_path, tmp_path))
    binary.touch(mode=0o755)
    assert isinstance(asyncio.run(photocraft.session(tmp_path, tmp_path, ["-v"])), McpSession)
    assert opened == [(binary, tmp_path, tmp_path, ["-v"])]


def test_mcp_session_when_misused_or_failing_then_raises_and_closes(tmp_path):
    async def check():
        session = McpSession()
        with pytest.raises(EngineUnavailable, match="not open"):
            await session.call("info", {})
        with pytest.raises(EngineUnavailable, match="before entering"):
            async with session:
                pass
        with pytest.raises(OSError):
            await session.open(tmp_path / "missing-cli", tmp_path, tmp_path)
        assert session._session is None
        session._session = object()
        with pytest.raises(RuntimeError, match="already open"):
            await session.open(tmp_path / "missing-cli", tmp_path, tmp_path)

    asyncio.run(check())


@pytest.mark.parametrize(
    "attributes, message",
    [
        ('viewBox="0 0 10"', "four numbers"),
        ('viewBox="0 0 0 10"', "finite and positive"),
        ('width="0" height="10"', "finite and positive"),
    ],
)
def test_svg_size_when_invalid_then_unsupported(tmp_path, attributes, message):
    path = tmp_path / "a.svg"
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {attributes}/>')
    with pytest.raises(UnsupportedRoute, match=message):
        svg_size(path)


def test_lib_inspect_when_size_undeclared_or_format_unknown_then_unsupported(tmp_path):
    deck = Presentation()
    size = deck.element.find("{*}sldSz")
    deck.element.remove(size)
    deck.save(str(tmp_path / "a.pptx"))
    with pytest.raises(UnsupportedRoute, match="slide size"):
        lib.inspect(tmp_path / "a.pptx")
    Image.new("RGB", (2, 2)).save(tmp_path / "a.png", dpi=(0, 0))
    with pytest.raises(UnsupportedRoute, match="DPI must be positive"):
        lib.inspect(tmp_path / "a.png")
    with pytest.raises(UnsupportedRoute, match="cannot inspect"):
        lib.inspect(tmp_path / "a.xyz")


def test_lib_run_when_route_or_page_invalid_then_raises(pdf, tmp_path):
    with pytest.raises(UnsupportedRoute):
        lib.run("inspect", pdf, pdf, policy="editable")
    with pytest.raises(IndexError):
        lib.run("extract_pages", pdf, tmp_path / "o.pdf", policy="editable", pages=[2])


@pytest.mark.parametrize("op, name", [("export_pages", "a.png"), ("extract_pages", "a.pdf")])
def test_lib_run_when_output_unwritable_then_engine_failed(tmp_path, pdf, op, name):
    src = pdf
    if name.endswith("png"):
        src = tmp_path / "in.png"
        Image.new("RGB", (2, 2)).save(src)
    with pytest.raises(EngineFailed):
        lib.run(op, src, tmp_path / "missing" / name, policy="fidelity", pages=[0])


@pytest.mark.parametrize("module, suffix", [("pypdfium2", "pdf"), ("resvg_py", "svg")])
def test_optional_rasterizers_when_input_corrupt_then_engine_failed(tmp_path, module, suffix):
    pytest.importorskip(module)
    src = tmp_path / f"bad.{suffix}"
    src.write_text("not a document")
    with pytest.raises(EngineFailed, match="lib "):
        lib.run("export_pages", src, tmp_path / "o.png", policy="fidelity")


def test_psd_inspect_when_input_corrupt_then_engine_failed(tmp_path):
    pytest.importorskip("psd_tools")
    src = tmp_path / "bad.psd"
    src.write_bytes(b"8BPS")
    with pytest.raises(EngineFailed, match="psd-tools"):
        lib.inspect(src)


def test_document_when_page_index_or_owner_invalid_then_raises(pdf, tmp_path):
    doc = mcruft.open(pdf)
    with pytest.raises(IndexError):
        doc.remove_pages([2])
    with pytest.raises(IndexError):
        doc.move_page(0, 2)
    orphan = Page("p", (1, 1), {"asset": "a", "index": 0})
    with pytest.raises(ValueError, match="belong to a document"):
        orphan.render(tmp_path / "p.png")


def test_merge_when_media_present_then_remaps_assets(tmp_path):
    doc = mcruft.new()
    doc.assets["v"] = Asset("v", tmp_path / "v.mp4", "video/mp4", "0")
    doc.media.append(Media("m", "v", "video", 1.5))
    merged = mcruft.merge([doc, doc])
    assert len({m.id for m in merged.media}) == len(merged.assets) == 2
    assert {m.asset for m in merged.media} == set(merged.assets)
    assert doc.media[0].asset == "v", "Merging must not modify its inputs"


def test_merge_when_asset_id_is_empty_then_absent_references_stay_absent(tmp_path):
    doc = mcruft.new()
    doc.assets[""] = Asset("", tmp_path / "a.pdf", "application/pdf", "0")
    doc.pages.append(Page("p", (1, 1), {"asset": "", "index": 0}))
    merged = mcruft.merge([doc])
    (asset,) = merged.assets.values()
    assert asset.derived_from is None and merged.pages[0].preview is None


def test_run_when_engine_named_then_never_falls_back(pdf, tmp_path):
    with pytest.raises(EngineUnavailable, match="missing"):
        run("extract_pages", pdf, tmp_path / "o.pdf", "editable", engine="missing", pages=[0])


def test_session_annotations_when_introspected_then_resolve():
    assert get_type_hints(cli.CliEngine.session)["return"] is McpSession


def test_edit_in_when_source_has_several_pages_then_unsupported(pdf):
    doc = mcruft.open(pdf)
    with (
        pytest.raises(UnsupportedRoute, match="No single-page editable route"),
        doc.pages[0].edit_in("photocraft"),
    ):
        pytest.fail("The body must not run")


def test_member_when_link_check_is_bypassed_then_still_confined(tmp_path, monkeypatch):
    from mcruft.package import member

    root = tmp_path / "root"
    root.mkdir()
    (root / "link").symlink_to(tmp_path)
    monkeypatch.setattr(Path, "is_symlink", lambda self: False)
    with pytest.raises(PackageError, match="outside package"):
        member(root, "link/file")


def test_save_when_target_invalid_then_package_error(pdf, tmp_path):
    doc = mcruft.open(pdf)
    with pytest.raises(PackageError, match="needs a package path"):
        doc.save()
    link = tmp_path / "link.mcruft"
    link.symlink_to(tmp_path)
    for action in (doc.save, mcruft.load):
        with pytest.raises(PackageError, match="must not be a symlink"):
            action(link)


def test_save_when_copy_or_manifest_fails_then_keeps_document_unsaved(pdf, tmp_path, monkeypatch):
    from mcruft import package

    def full(*args, **kwargs):
        raise OSError("disk full")

    for module, name in ((package.shutil, "copyfileobj"), (package.os, "replace")):
        doc, root = mcruft.open(pdf), tmp_path / f"{name}.mcruft"
        with monkeypatch.context() as patch:
            patch.setattr(module, name, full)
            with pytest.raises(PackageError, match="disk full"):
                doc.save(root)
        assert doc.path is None
        assert not (root / "manifest.json").exists()
    assert not list((tmp_path / "copyfileobj.mcruft/assets").iterdir()), "Partial copy left behind"


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda m: m["pages"][0]["source"].update(index=-1), "Invalid page references"),
        (lambda m: m["pages"][0]["source"].update(asset="gone"), "Invalid page references"),
        (
            lambda m: m["media"].append(
                {"id": "m", "asset": "gone", "kind": "audio", "duration_s": 1}
            ),
            "Invalid media asset",
        ),
        (lambda m: m.pop("pages"), "Cannot load package"),
    ],
)
def test_load_when_manifest_inconsistent_then_package_error(pdf, tmp_path, change, message):
    root = tmp_path / "a.mcruft"
    mcruft.open(pdf).save(root)
    manifest = json.loads((root / "manifest.json").read_text())
    change(manifest)
    (root / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PackageError, match=message):
        mcruft.load(root)


def test_refresh_when_asset_changed_or_missing(pdf, tmp_path, isolated):
    second = tmp_path / "second.png"
    Image.new("RGB", (2, 2)).save(second)
    doc = mcruft.open(pdf)
    doc.add_file(second)
    pdf.write_bytes(pdf.read_bytes() + b"\n")
    for page in doc.pages:
        page.preview = page.source["asset"]
    report = doc.refresh()
    assert len(report.warnings) == 1
    assert [page.preview is None for page in doc.pages] == [True, True, False]
    pdf.unlink()
    with pytest.raises(PackageError, match="Cannot refresh"):
        doc.refresh()


def test_convert_when_only_outline_applies_then_runs_it_directly(isolated, pdf, tmp_path):
    fake = Fake(("outline_text", "pdf", "pdf", "fidelity"))
    registry.register(fake)
    report = mcruft.convert_fidelity(pdf, tmp_path / "out.pdf")
    assert (report.op, report.engine) == ("convert", "fake")
    assert [call[0] for call in fake.calls] == ["outline_text"]


@pytest.mark.parametrize("target", ["out.pdf", "out.svg"])
def test_convert_when_no_fidelity_chain_then_unsupported(isolated, tmp_path, target):
    src = tmp_path / "in.xyz"
    src.touch()
    with pytest.raises(UnsupportedRoute, match="No route: xyz"):
        mcruft.convert_fidelity(src, tmp_path / target)


class Sized(Fake):
    """A fake engine whose files have a fixed number of pages."""

    count = 1

    def inspect(self, path):
        return [(10, 10)] * self.count


INSPECT = ("inspect", "xyz", "xyz", "editable")


def sized_document(tmp_path, count, *routes):
    engine = Sized(INSPECT, *routes)
    engine.count = count
    registry.register(engine)
    src = tmp_path / "in.xyz"
    src.touch()
    return mcruft.open(src)


@pytest.mark.parametrize("count, message", [(1, "No PDF export route"), (2, "multi-page xyz")])
def test_export_pdf_when_source_has_no_route_then_explains(isolated, tmp_path, count, message):
    doc = sized_document(tmp_path, count)
    with pytest.raises(UnsupportedRoute, match=message):
        doc.export(tmp_path / "out.pdf", policy="fidelity")


def test_export_pdf_when_engine_writes_wrong_pages_then_keeps_destination(isolated, tmp_path):
    doc = sized_document(tmp_path, 1, ("export_pages", "xyz", "pdf", "editable"))
    engine = registry.route("inspect", "xyz", "xyz", "editable")[0]

    def run_wrongly(op, src, dst, **opts):
        with PdfWriter() as writer:
            writer.add_blank_page(10, 10)
            writer.add_blank_page(10, 10)
            writer.write(dst)
        return mcruft.Report(op, "editable", "fake", outputs=[dst])

    engine.run = run_wrongly
    dst = tmp_path / "out.pdf"
    dst.write_text("previous export")
    with pytest.raises(EngineFailed, match="fake wrote 2 pages instead of 1"):
        doc.export(dst, policy="editable")
    assert dst.read_text() == "previous export"


def test_export_png_when_only_whole_file_route_then_needs_single_page(isolated, tmp_path):
    doc = sized_document(tmp_path, 2)
    with pytest.raises(UnsupportedRoute):
        doc.export(tmp_path / "out.png", policy="fidelity")


def test_export_png_when_single_page_has_whole_file_route_then_converts(isolated, tmp_path):
    doc = sized_document(tmp_path, 1, ("convert", "xyz", "png", "fidelity"))
    engine = registry.route("inspect", "xyz", "xyz", "editable")[0]
    engine.run = lambda op, src, dst, **opts: (
        dst.write_text(op) and mcruft.Report(op, "fidelity", outputs=[dst])
    )
    report = doc.export(tmp_path / "out.png", policy="fidelity")
    assert report.outputs == [tmp_path / "out-0000.png"]
    assert report.outputs[0].read_text() == "convert"


def test_export_pptx_when_fidelity_then_builds_deck_from_page_images(isolated, pdf, tmp_path):
    pytest.importorskip("pypdfium2")
    fake = Fake(("build_deck", "png", "pptx", "fidelity"))
    fake.run = lambda op, src, dst, **opts: (
        fake.calls.append(opts) or dst.touch() or mcruft.Report(op, "fidelity", "fake")
    )
    registry.register(fake)
    dst = tmp_path / "deck.pptx"
    report = mcruft.open(pdf).export(dst, policy="fidelity", dpi=36)
    assert report.outputs == [dst]
    assert len(fake.calls[0]["images"]) == 2 and fake.calls[0]["size"] == (200, 300)


@pytest.fixture
def bundler():
    path = Path(__file__).resolve().parents[3] / "tools/bundle_cli.py"
    spec = importlib.util.spec_from_file_location("bundle_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def script(path, body):
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return path


def test_bundle_when_request_invalid_then_raises(bundler, tmp_path, monkeypatch):
    monkeypatch.setattr(bundler.shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="batch-1"):
        bundler.bundle("wordcraft")
    with pytest.raises(FileNotFoundError, match="pdfcraft-cli"):
        bundler.bundle("pdfcraft")
    with pytest.raises(ValueError, match="No version number"):
        bundler.bundle("pdfcraft", script(tmp_path / "cli", "echo unknown"), tmp_path)
    with pytest.raises(FileNotFoundError, match="lipo"):
        bundler.bundle("pdfcraft", script(tmp_path / "cli", "echo 1.2.3"), tmp_path)
    lipo = script(tmp_path / "lipo", "echo x86_64")
    monkeypatch.setattr(bundler.shutil, "which", lambda name: str(lipo))
    with pytest.raises(ValueError, match="not built for arm64"):
        bundler.bundle("pdfcraft", script(tmp_path / "cli", "echo 1.2.3"), tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())


@pytest.mark.parametrize("universal", [True, False])
def test_bundle_main_when_lipo_present_then_thins_universal_binaries_only(
    bundler, tmp_path, monkeypatch, capsys, universal
):
    binary = script(tmp_path / "pdfcraft-cli", "echo 1.2.3")
    archs = "x86_64 arm64" if universal else "arm64"
    log = tmp_path / "log"
    lipo = script(tmp_path / "lipo", f'echo "$*" >> "{log}"\necho "{archs}"')
    monkeypatch.setattr(bundler.shutil, "which", lambda name: str(lipo))
    out, licenses = tmp_path / "dist", tmp_path / "licenses"
    (licenses / "nested").mkdir(parents=True)
    (licenses / "nested/LICENSE").write_text("terms")
    argv = ["bundle_cli", "pdfcraft", "--binary", binary, "--out", out, "--license-dir", licenses]
    monkeypatch.setattr("sys.argv", [str(arg) for arg in argv])
    bundler.main()
    wheel = Path(capsys.readouterr().out.strip())
    assert wheel.parent == out
    with zipfile.ZipFile(wheel) as archive:
        assert "mcruft_pdfcraft_bin-1.2.3.dist-info/licenses/nested/LICENSE" in archive.namelist()
    assert ("-thin arm64" in log.read_text()) == universal


@pytest.mark.parametrize("content", [b"", b"not a document", b"PK\x03\x04broken zip"])
@pytest.mark.parametrize("suffix", ["pdf", "pptx", "svg", "png", "jpg"])
def test_open_when_file_is_corrupt_then_engine_failed(tmp_path, suffix, content):
    path = tmp_path / f"broken.{suffix}"
    path.write_bytes(content)
    with pytest.raises(EngineFailed, match=f"broken.{suffix}"):
        mcruft.open(path)


@pytest.mark.parametrize("suffix", ["pdf", "pptx", "svg", "png", "psd", "ai", "xyz"])
def test_open_when_file_is_missing_then_file_not_found(tmp_path, suffix):
    with pytest.raises(FileNotFoundError):
        mcruft.open(tmp_path / f"absent.{suffix}")


@pytest.mark.parametrize("op", ["extract_pages", "combine"])
def test_pdf_assembly_when_source_is_corrupt_then_engine_failed(tmp_path, op):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.7\nnothing else")
    opts = {"pages": [0]} if op == "extract_pages" else {"paths": [path]}
    with pytest.raises(EngineFailed, match="broken.pdf"):
        lib.run(op, path, tmp_path / "out.pdf", policy="editable", **opts)


def test_open_when_presentation_xml_is_broken_then_engine_failed(tmp_path):
    good, bad = tmp_path / "good.pptx", tmp_path / "bad.pptx"
    Presentation().save(good)
    with zipfile.ZipFile(good) as source, zipfile.ZipFile(bad, "w") as target:
        for name in source.namelist():
            target.writestr(name, b"<broken" if name.endswith(".xml") else source.read(name))
    with pytest.raises(EngineFailed, match="bad.pptx"):
        mcruft.open(bad)


@pytest.mark.parametrize(
    "error, expected",
    [
        (OSError("Truncated File Read"), EngineFailed),
        (PermissionError(13, "denied"), PermissionError),
    ],
)
def test_inspect_when_reading_fails_then_only_parse_errors_are_translated(
    tmp_path, monkeypatch, error, expected
):
    def fail(path):
        raise error

    monkeypatch.setattr(lib, "page_sizes", fail)
    with pytest.raises(expected):
        lib.inspect(tmp_path / "a.png")


def test_edit_in_when_page_disappears_then_document_keeps_its_page(pdf):
    page = mcruft.open(pdf).pages[1]
    source, size = dict(page.source), page.size
    with (
        pytest.raises(EngineFailed, match="has 1 pages, so page 1 is gone"),
        page.edit_in("pdfcraft") as path,
        PdfWriter() as writer,
    ):
        writer.add_blank_page(10, 10)
        writer.write(path)
    assert (page.source, page.size) == (source, size) and len(page._document.assets) == 1
    assert path.is_file(), "the edited file must survive for recovery"


def test_run_cli_when_reason_is_on_stdout_then_error_shows_it(tmp_path):
    tool = tmp_path / "tool"
    tool.write_text("#!/bin/sh\necho 'unsupported media'\nexit 1\n")
    tool.chmod(0o755)
    with pytest.raises(EngineFailed, match="unsupported media"):
        cli.run_cli([tool])


@pytest.mark.parametrize("indent", [None, 2])
def test_json_values_when_document_spans_lines_then_warnings_are_found(indent):
    output = json.dumps({"results": [{"warnings": ["linked, not embedded"]}]}, indent=indent)
    assert [cli.json_warnings(value) for value in cli.json_values(output)] == [
        ["linked, not embedded"]
    ]
    assert cli.json_values('working\n{"a": 1}\n[2]\n') == [{"a": 1}, [2]]
