# this_file: packages/mcruft_designcraft/tests/test_designcraft.py
import json

import mcruft
import pytest
from mcruft import EngineFailed, UnsupportedRoute
from mcruft.engines.cli import run_cli
from mcruft_designcraft import engine
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader

pytestmark = pytest.mark.skipif(not engine.available(), reason="designcraft-cli not installed")


def test_unknown_route(tmp_path):
    with pytest.raises(UnsupportedRoute):
        engine.run("convert", tmp_path / "in.unknown", tmp_path / "out.unknown", policy="editable")


def test_declared_routes_and_page_base(tmp_path):
    idml = tmp_path / "in.idml"
    run_cli([engine.binary(), "run", "--sample", "--export", idml])
    original = idml.read_bytes()
    native = tmp_path / "in.designcraft"
    run_cli([engine.binary(), "run", "--in", idml, "--export", native])
    inputs = {"idml": idml, "designcraft": native}
    exercised = set()
    for n, cap in enumerate(engine.capabilities()):
        if cap.op in ("frames", "set_text", "set_image"):
            continue  # Covered by the frame tests below.
        dst = tmp_path / f"route-{n}.{cap.dst}"
        if cap.op == "inspect":
            assert engine.inspect(inputs[cap.src]) == [(612, 792)] * 4
        else:
            report = engine.run(
                cap.op, inputs[cap.src], dst, policy=cap.policy, pages=[2, 0, 2], dpi=36
            )
            assert all(p.stat().st_size > 0 for p in report.outputs)
            if cap.dst == "pdf":
                pdf = PdfReader(dst)
                assert len(pdf.pages) == (3 if cap.op == "export_pages" else 4)
                if cap.op == "export_pages":
                    assert "SPRING ISSUE  ·  3" in pdf.pages[0].extract_text()
                    assert pdf.pages[0].extract_text() == pdf.pages[2].extract_text()
                    assert pdf.pages[0].extract_text() != pdf.pages[1].extract_text()
            if cap.dst == "pptx":
                assert len(Presentation(dst).slides) == 4
            if cap.dst in ("idml", "designcraft"):
                assert engine.inspect(dst) == [(612, 792)] * 4
            if cap.dst == "png":
                assert report.outputs == [
                    dst.with_name(f"{dst.stem}-{i:04d}.png") for i in [2, 0, 2]
                ]
                for path in report.outputs:
                    with Image.open(path) as image:
                        assert image.size == (306, 396)
                assert report.outputs[0].read_bytes() != report.outputs[1].read_bytes()
        exercised.add((cap.op, cap.src, cap.dst, cap.policy))
    assert {
        (c.op, c.src, c.dst, c.policy)
        for c in engine.capabilities()
        if c.op not in ("frames", "set_text", "set_image")
    } <= exercised
    # Compare the CLI's all-pages render with individual pages: --page is 0-based.
    all_dir = tmp_path / "reference"
    run_cli(
        [
            engine.binary(),
            "run",
            "--in",
            idml,
            "--cmd",
            'layout.documentSetup={"bleed":0}',
            "--scale",
            "0.5",
            "--all-pages",
            all_dir,
        ]
    )
    report = engine.run("export_pages", idml, tmp_path / "all.png", policy="fidelity", dpi=36)
    assert len(report.outputs) == 4
    for i, path in enumerate(report.outputs):
        assert path.read_bytes() == (all_dir / f"page-{i + 1:03d}.png").read_bytes()
    pdf_report = engine.run("export_pages", native, tmp_path / "all.pdf", policy="editable")
    assert len(PdfReader(pdf_report.outputs[0]).pages) == 4
    assert idml.read_bytes() == original, "Removing export bleed must not modify the source"


@pytest.mark.parametrize("suffix", ["idml", "designcraft"])
def test_set_text_when_frame_edited_then_only_that_text_changes(tmp_path, suffix):
    source = tmp_path / f"in.{suffix}"
    save = "file.exportIdml" if suffix == "idml" else "file.save"
    commands = [
        ("file.new", {"width": 400, "height": 600, "pages": 3, "facingPages": True}),
        ("frame.create", {"spread": 1, "rect": [20, 20, 220, 80], "content": "text", "text": "A"}),
        (
            "frame.create",
            {"spread": 1, "rect": [450, 40, 650, 100], "content": "text", "text": "A"},
        ),
        ("selection.set", {"ids": [13]}),
        ("transform.rotate", {"angle": 90}),
        (save, {"path": str(source)}),
    ]
    args = [arg for name, value in commands for arg in ("--cmd", f"{name}={json.dumps(value)}")]
    run_cli([engine.binary(), "run", *args])
    original = source.read_bytes()
    doc = mcruft.open(source)
    assert doc.pages[0].load_frames() == []
    left, right = doc.pages[1].load_frames(), doc.pages[2].load_frames()
    assert [(f.kind, f.text, f.rotation) for f in left + right] == [
        ("text", "A", 0),
        ("text", "A", pytest.approx(-90)),
    ]
    # Boxes are relative to the page, although DesignCraft reports spread coordinates.
    assert left[0].bbox == pytest.approx((20, 20, 200, 60))
    x, _, width, height = right[0].bbox
    assert (width, height) == pytest.approx((60, 200)) and 0 <= x < 400
    report = right[0].set_text("New\ntext")
    assert report.losses and source.read_bytes() == original
    assert doc.pages[2].load_frames()[0].text == "New\ntext"
    assert doc.pages[1].load_frames()[0].text == "A"
    with pytest.raises(EngineFailed, match="no text frame 999"):
        engine.run(
            "set_text",
            source,
            tmp_path / f"x.{suffix}",
            policy="editable",
            frame="999",
            page=0,
            text="",
        )
    with pytest.raises(IndexError):
        engine.frames(source, 3)


@pytest.mark.parametrize("suffix", ["idml", "designcraft"])
def test_frames_when_text_has_soft_return_then_reads_and_edits_it(tmp_path, suffix):
    source = tmp_path / f"in.{suffix}"
    save = "file.exportIdml" if suffix == "idml" else "file.save"
    frame = {"spread": 0, "rect": [20, 20, 220, 80], "content": "text", "text": "one\u2028two"}
    commands = [("frame.create", frame), (save, {"path": str(source)})]
    args = [arg for name, value in commands for arg in ("--cmd", f"{name}={json.dumps(value)}")]
    run_cli([engine.binary(), "run", *args])
    page = mcruft.open(source).pages[0]
    (loaded,) = page.load_frames()
    assert loaded.text == "one\u2028two"
    for text in ("$0.99", "US$$100 ${a} $last", "three\u2028four"):
        loaded.set_text(text)
        assert page.load_frames()[0].text == text
        (loaded,) = page.frames


def test_set_text_when_story_has_table_then_refused_and_document_unchanged(tmp_path):
    source = tmp_path / "in.designcraft"
    frame = {"spread": 0, "rect": [20, 20, 320, 200], "content": "text", "text": "Hello"}
    commands = [
        ("frame.create", frame),
        ("text.select", {"story": 9, "anchor": 5, "focus": 5}),
        ("table.insert", {"rows": 2, "cols": 2}),
        ("file.save", {"path": str(source)}),
    ]
    args = [arg for name, value in commands for arg in ("--cmd", f"{name}={json.dumps(value)}")]
    run_cli([engine.binary(), "run", *args])
    doc = mcruft.open(source)
    (loaded,) = doc.pages[0].load_frames()
    with pytest.raises(UnsupportedRoute, match="table"):
        loaded.set_text("x")
    assert len(doc.assets) == 1


@pytest.mark.parametrize("suffix", ["idml", "designcraft"])
def test_set_image_when_frame_has_picture_then_replaces_and_embeds_it(tmp_path, suffix):
    for name, color, size in (("red", "#ff0000", (80, 40)), ("blue", "#0000ff", (40, 80))):
        Image.new("RGB", size, color).save(tmp_path / f"{name}.png")
    with Image.open(tmp_path / "blue.png") as image:  # Over the length limit of command lines.
        image.resize((800, 1600)).save(tmp_path / "blue.png", compress_level=0)
    source = tmp_path / f"in.{suffix}"
    save = "file.exportIdml" if suffix == "idml" else "file.save"
    red = {"path": str(tmp_path / "red.png"), "spread": 0, "x": 50, "y": 50}
    commands = [("file.place", red | {"width": 200}), (save, {"path": str(source)})]
    args = [arg for name, value in commands for arg in ("--cmd", f"{name}={json.dumps(value)}")]
    run_cli([engine.binary(), "run", *args])
    page = mcruft.open(source).pages[0]
    (frame,) = page.load_frames()
    assert frame.kind == "image"
    assert [loss.kind for loss in frame.set_image(tmp_path / "blue.png").losses] == ["layout"]
    (tmp_path / "blue.png").unlink()  # The edited document must not need it.
    page.render(tmp_path / "out.png", dpi=72)
    with Image.open(tmp_path / "out.png") as image:
        red_, _, blue = image.convert("RGB").getpixel((150, 100))
    assert blue - red_ > 150
