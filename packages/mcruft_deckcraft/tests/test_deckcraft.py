# this_file: packages/mcruft_deckcraft/tests/test_deckcraft.py
import hashlib

import mcruft
import pytest
from mcruft import UnsupportedRoute
from mcruft.engines.cli import run_cli
from mcruft_deckcraft import engine
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Pt
from pypdf import PdfReader

pytestmark = pytest.mark.skipif(not engine.available(), reason="deckcraft-cli not installed")


def test_unknown_route(tmp_path):
    with pytest.raises(UnsupportedRoute):
        engine.run("convert", tmp_path / "in.unknown", tmp_path / "out.unknown", policy="editable")


def test_declared_routes(tmp_path):
    src = tmp_path / "in.pptx"
    prs = Presentation()
    prs.slide_width, prs.slide_height = Pt(144), Pt(72)
    for text in ("First", "Second"):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.shapes.add_textbox(Pt(2), Pt(2), Pt(80), Pt(40)).text = text
    prs.save(src)
    native = tmp_path / "in.deckcraft"
    run_cli([engine.binary(), "convert", src, native])
    png = tmp_path / "in.png"
    Image.new("RGB", (96, 48), "red").save(png)
    inputs = {"pptx": src, "deckcraft": native, "png": png}
    exercised = set()
    for n, cap in enumerate(engine.capabilities()):
        if cap.op in ("frames", "set_text", "set_image", "place_media"):
            continue  # Covered by the frame and media tests.
        dst = tmp_path / f"route-{n}.{cap.dst}"
        if cap.op == "inspect":
            assert engine.inspect(inputs[cap.src]) == [(144, 72)] * 2
        else:
            report = engine.run(
                cap.op,
                inputs[cap.src],
                dst,
                policy=cap.policy,
                pages=[1, 0, 1],
                dpi=144,
                images=[png, png],
                size=(144, 72),
            )
            assert all(p.stat().st_size > 0 for p in report.outputs)
            if cap.dst == "pdf":
                pages = PdfReader(dst).pages
                assert len(pages) == (3 if cap.op == "export_pages" else 2)
                assert [p.extract_text().strip() for p in pages] == (
                    ["Second", "First", "Second"]
                    if cap.op == "export_pages"
                    else ["First", "Second"]
                )
                assert any(loss.kind == "raster" for loss in report.losses)
            if cap.dst == "png":
                assert report.outputs == [
                    dst.with_name(f"{dst.stem}-{i:04d}.png") for i in [1, 0, 1]
                ]
                for path in report.outputs:
                    with Image.open(path) as image:
                        assert image.size == (288, 144)
            if cap.dst == "pptx":
                deck = Presentation(dst)
                assert len(deck.slides) == 2
                if cap.op == "build_deck":
                    assert (deck.slide_width / 12700, deck.slide_height / 12700) == (144, 72)
                    for slide in deck.slides:
                        assert len(slide.shapes) == 1
                        shape = slide.shapes[0]
                        assert shape.shape_type == MSO_SHAPE_TYPE.PICTURE
                        assert (shape.left, shape.top, shape.width, shape.height) == (
                            0,
                            0,
                            Pt(144),
                            Pt(72),
                        )
                    assert report.losses[0].detail == "slides are images"
            if cap.dst == "md":
                assert "First" in dst.read_text() and "Second" in dst.read_text()
        exercised.add((cap.op, cap.src, cap.dst, cap.policy))
    assert {
        (c.op, c.src, c.dst, c.policy)
        for c in engine.capabilities()
        if c.op not in ("frames", "set_text", "set_image", "place_media")
    } <= exercised
    for ext, policy in (("pdf", "editable"), ("png", "fidelity")):
        report = engine.run("export_pages", src, tmp_path / f"all.{ext}", policy=policy)
        assert (
            len(PdfReader(report.outputs[0]).pages) == 2
            if ext == "pdf"
            else len(report.outputs) == 2
        )
    with pytest.raises(ValueError):
        engine.run("build_deck", png, tmp_path / "empty.pptx", policy="fidelity", images=[])


def test_png_page_selection(tmp_path):
    source = tmp_path / "selection.pptx"
    deck = Presentation()
    deck.slide_width, deck.slide_height = Pt(144), Pt(72)
    for text in ("First slide", "Second slide"):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_textbox(Pt(2), Pt(2), Pt(120), Pt(40)).text = text
    deck.save(source)
    hashes = []
    for name, pages in (("forward", [0, 1]), ("reverse", [1, 0]), ("repeat", [1, 0, 1])):
        report = engine.run(
            "export_pages", source, tmp_path / f"{name}.png", policy="fidelity", pages=pages, dpi=72
        )
        hashes.append([hashlib.sha256(p.read_bytes()).hexdigest() for p in report.outputs])
    assert hashes[0][0] != hashes[0][1], "Different slide text must render differently"
    assert hashes[1] == hashes[0][::-1], "Selection order must be preserved"
    assert hashes[2] == [hashes[0][1], hashes[0][0], hashes[0][1]]


@pytest.mark.parametrize("suffix", ["pptx", "deckcraft"])
def test_set_text_when_frame_edited_then_only_that_text_changes(tmp_path, suffix):
    source, png = tmp_path / "in.pptx", tmp_path / "in.png"
    Image.new("RGB", (10, 10), "red").save(png)
    deck = Presentation()
    for _ in range(2):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(40), Pt(300), Pt(60))
        box.text, box.text_frame.word_wrap = "Same", True
        turned = slide.shapes.add_textbox(Pt(100), Pt(200), Pt(200), Pt(40))
        turned.text, turned.rotation, turned.text_frame.word_wrap = "Same", 90, True
        slide.shapes.add_picture(str(png), Pt(0), Pt(0), Pt(20), Pt(20))
    deck.save(source)
    if suffix != "pptx":
        native = tmp_path / f"in.{suffix}"
        run_cli([engine.binary(), "convert", source, native])
        source = native
    original = source.read_bytes()
    doc = mcruft.open(source)
    first, second = doc.pages
    plain, turned, picture = second.load_frames()
    assert [f.kind for f in second.frames] == ["text", "text", "image"]
    assert plain.bbox == pytest.approx((50, 40, 300, 60)) and plain.rotation == 0
    assert turned.bbox == pytest.approx((180, 120, 40, 200)) and turned.rotation == 90
    assert picture.bbox == pytest.approx((0, 0, 20, 20))
    with pytest.raises(UnsupportedRoute):
        picture.set_text("nothing")
    report = plain.set_text("New\ntext")
    turned.set_text("Turned")
    assert report.losses and source.read_bytes() == original
    assert [f.text for f in second.load_frames()[:2]] == ["New\ntext", "Turned"]
    assert [f.text for f in first.load_frames()[:2]] == ["Same", "Same"]
    doc.export(tmp_path / "out.pdf", policy="editable")
    pages = [page.extract_text().split() for page in PdfReader(tmp_path / "out.pdf").pages]
    assert sorted(pages[0]) == ["Same", "Same"] and sorted(pages[1]) == ["New", "Turned", "text"]


def test_set_text_when_cleared_then_frame_is_empty(tmp_path):
    source = tmp_path / "in.pptx"
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.shapes.add_textbox(Pt(5), Pt(5), Pt(90), Pt(30)).text = "Words"
    deck.save(source)
    page = mcruft.open(source).pages[0]
    (frame,) = page.load_frames()
    for text in ("", "\n", "Back\u2028again"):
        frame.set_text(text)
    assert "Back" in page.load_frames()[0].text


@pytest.mark.parametrize("suffix", ["pptx", "deckcraft"])
def test_set_image_when_picture_is_in_group_then_only_it_changes(tmp_path, suffix):
    for name, color in (("red", "#ff0000"), ("blue", "#0000ff")):
        Image.new("RGB", (80, 40), color).save(tmp_path / f"{name}.png")
    deck = Presentation()
    shapes = deck.slides.add_slide(deck.slide_layouts[6]).shapes
    shapes.add_picture(str(tmp_path / "red.png"), Pt(50), Pt(50), Pt(200), Pt(100))
    group = shapes.add_group_shape()
    group.shapes.add_picture(str(tmp_path / "red.png"), Pt(300), Pt(50), Pt(200), Pt(100))
    source = tmp_path / "in.pptx"
    deck.save(source)
    if suffix != "pptx":
        mcruft.convert(source, tmp_path / f"in.{suffix}", policy="editable")
        source = tmp_path / f"in.{suffix}"
    page = mcruft.open(source).pages[0]
    _, holder = page.load_frames()
    (frame,) = holder.children
    box = frame.bbox
    assert frame.set_image(tmp_path / "blue.png").losses == []
    assert frame.bbox == box
    page.render(tmp_path / "out.png", dpi=72)
    with Image.open(tmp_path / "out.png") as image:
        colors = [image.convert("RGB").getpixel(point) for point in ((150, 100), (400, 100))]
    assert colors[0][0] - colors[0][2] > 150, "the other picture must stay red"
    assert colors[1][2] - colors[1][0] > 150, "the picture in the group must be blue"
