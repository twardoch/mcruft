# this_file: packages/mcruft/tests/test_frames.py
"""Check frame listing and text replacement without any product CLI."""

import json
import zipfile
from pathlib import Path

import mcruft
import pytest
from mcruft import EngineFailed, Frame, UnsupportedRoute
from mcruft.engines import registry
from mcruft.frames import check_edit, check_layout, fills, rotated_bounds, same_text
from mcruft_deckcraft import engine as deckcraft
from mcruft_designcraft import engine as designcraft
from PIL import Image

from .fakes import Fake


class TextEngine(Fake):
    """Keep one text per line of a `.idml` file; line `!` ignores edits, as some CLIs do."""

    name = "designcraft"  # `edit_in` accepts only known products

    def __init__(self):
        super().__init__(
            *[(op, "idml", "idml", "editable") for op in ("inspect", "frames", "set_text")],
            ("set_image", "idml", "idml", "editable"),
        )

    def inspect(self, path):
        return [(100, 100)]

    def frames(self, path, index):
        lines = path.read_text().splitlines()
        items = [Frame(str(n), "text", (0, n, len(t), 1), text=t) for n, t in enumerate(lines)]
        return [
            Frame("g", "group", (0, 0, 9, 9), children=items),
            Frame("v", "vector", (0, 0, 1, 1)),
        ]

    def run(self, op, src, dst, *, policy, **opts):
        lines = src.read_text().splitlines()
        if lines[int(opts["frame"])] != "!":
            lines[int(opts["frame"])] = opts["text"]
        dst.write_text("\n".join(lines))
        return mcruft.Report(op, policy, self.name, "1", [dst])


@pytest.fixture
def page(isolated, tmp_path):
    registry.register(TextEngine())
    source = tmp_path / "in.idml"
    source.write_text("one\n!")
    return mcruft.open(source).pages[0]


@pytest.mark.parametrize("saved", [False, True])
def test_set_text_when_text_frame_then_edits_a_derived_copy(page, tmp_path, saved):
    doc = page._document
    if saved:
        doc.save(tmp_path / "doc.mcruft")
    source = doc.assets[page.source["asset"]].path
    group, _ = page.load_frames()
    report = group.children[0].set_text("longer")
    edited = doc.assets[page.source["asset"]]
    assert source.read_text() == "one\n!" and edited.path.read_text() == "longer\n!"
    assert edited.role == "derived" and report.outputs == [edited.path]
    # The frame object stays usable and reflects the new box.
    assert (group.children[0].text, group.children[0].bbox[2]) == ("longer", 6)
    group.children[0].set_text("two")
    assert doc.assets[page.source["asset"]].path.read_text() == "two\n!"
    assert not [p for p in edited.path.parent.iterdir() if "-text" in p.name]


def test_set_text_when_engine_ignores_it_then_document_is_unchanged(page):
    before = dict(page.source)
    group, _ = page.load_frames()
    with pytest.raises(EngineFailed, match="does not hold the new text"):
        group.children[1].set_text("new")
    assert page.source == before and len(page._document.assets) == 1


def test_set_text_when_frame_unusable_then_refused(page):
    group, vector = page.load_frames()
    with pytest.raises(UnsupportedRoute, match="kind vector"):
        vector.set_text("x")
    page.load_frames()
    for stale in (group.children[0], Frame("1", "text", (0, 0, 1, 1))):
        with pytest.raises(ValueError, match="load_frames"):
            stale.set_text("x")


def test_edit_in_when_file_changed_then_frames_are_dropped(page):
    page.load_frames()
    with page.edit_in("designcraft") as path:
        path.write_text("three")
    assert page.frames == []


def test_load_frames_when_format_has_no_frames_then_unsupported(isolated, pdf, tmp_path):
    with pytest.raises(UnsupportedRoute):
        mcruft.open(pdf).pages[0].load_frames()
    with pytest.raises(UnsupportedRoute, match="cannot list frames"):
        registry.route("inspect", "pdf", "pdf", "editable")[0].frames(pdf, 0)


@pytest.mark.parametrize("degrees, bounds", [(0, (10, 10, 40, 20)), (90, (20, 0, 20, 40))])
def test_rotated_bounds_when_turned_then_keeps_centre(degrees, bounds):
    assert rotated_bounds(10, 10, 40, 20, degrees) == pytest.approx(bounds)


@pytest.fixture
def calls(monkeypatch):
    """Answer the adapters' CLI calls by command name and record the arguments."""
    recorded = []

    def call(args, report=None):
        args = [str(arg) for arg in args]
        if args[0] == "script":  # The adapter deletes the file, so record its steps.
            args[1:2] = [json.loads(line) for line in Path(args[1]).read_text().split("\n")]
        recorded.append(args)
        commands = [args[i + 1] for i, arg in enumerate(args) if arg == "--cmd"]
        return "\n".join(REPLIES.get(command, "{}") for command in commands)

    for engine in (deckcraft, designcraft):
        monkeypatch.setattr(engine, "call", call)
        monkeypatch.setattr(engine, "version", lambda: "99.0.0")
    return recorded


ITEMS = [
    {
        "id": 1,
        "kind": "<group>",
        "bounds": [100, 0, 200, 50],
        "children": [{"id": 2, "kind": "<text frame>", "story": 7, "bounds": [110, 10, 150, 20]}],
    },
    {"id": 3, "kind": "<text frame>", "story": 7, "bounds": [0, 0, 50, 50]},
    {"id": 4, "kind": "<ellipse>", "bounds": [300, 0, 320, 50]},
]
SHAPES = [
    {
        "id": 1,
        "kind": "group",
        "box": [0, 0, 9, 9],
        "children": [
            {"id": 2, "kind": "placeholder", "box": [0, 0, 4, 2], "rotation": 90, "text": ""}
        ],
    },
    {"id": 3, "kind": "shape", "box": [0, 0, 1, 1], "text": "label"},
    {"id": 4, "kind": "shape", "box": [0, 0, 1, 1]},
]
PAGES = [{"index": 0, "bounds": [0, 0, 100, 50]}, {"index": 1, "bounds": [100, 0, 200, 50]}]
REPLIES = {
    "document.inspect": json.dumps({"pageCount": 2, "spreads": [{"pages": PAGES, "items": ITEMS}]}),
    'transform.info={"ids": [1]}': '{"rotation": -0.0}',
    'transform.info={"ids": [2]}': '{"rotation": 30.0}',
    'story.get={"story": 7}': '{"text": "whole story"}',
    'slide.inspect={"index": 1}': "slide.inspect → " + json.dumps({"shapes": SHAPES}),
}


def test_designcraft_frames_when_listed_then_uses_page_coordinates(calls, tmp_path):
    (group,) = designcraft.frames(tmp_path / "a.idml", 1)
    assert (group.id, group.kind, group.bbox, group.text) == ("1", "group", (0, 0, 100, 50), None)
    (child,) = group.children
    assert (child.kind, child.bbox, child.rotation) == ("text", (10, 10, 40, 10), -30)
    assert child.text == "whole story"
    monkey = REPLIES["document.inspect"].replace(
        '[100, 0, 200, 50], "children"', '[900, 0, 910, 50], "children"'
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(REPLIES, "document.inspect", monkey)
        assert designcraft.frames(tmp_path / "a.idml", 1) == []


@pytest.mark.parametrize(
    "suffix, save", [("idml", "file.exportIdml"), ("designcraft", "file.save")]
)
def test_designcraft_set_text_when_frames_are_linked_then_reports_it(calls, tmp_path, suffix, save):
    src, dst = tmp_path / f"a.{suffix}", tmp_path / f"b.{suffix}"
    report = designcraft.run("set_text", src, dst, policy="editable", page=1, frame="2", text="x")
    assert calls[-1] == [
        "script",
        {"command": "story.setText", "params": {"story": 7, "text": "x"}},
        {"command": save, "params": {"path": str(dst)}},
        "--in",
        str(src),
    ]
    assert list(tmp_path.iterdir()) == [], "the script must be deleted"
    assert [loss.kind for loss in report.losses] == ["effects", "layout"]
    with pytest.raises(EngineFailed, match="no text frame 4"):
        designcraft.run("set_text", src, dst, policy="editable", page=1, frame="4", text="x")


def test_designcraft_set_text_when_frame_is_alone_then_only_format_loss(
    calls, tmp_path, monkeypatch
):
    single = json.dumps({"spreads": [{"items": ITEMS[1:]}]})
    monkeypatch.setitem(REPLIES, "document.inspect", single)
    src, dst = tmp_path / "a.idml", tmp_path / "b.idml"
    report = designcraft.run("set_text", src, dst, policy="editable", page=0, frame="3", text="x")
    assert [loss.kind for loss in report.losses] == ["effects"]


def test_deckcraft_when_frames_listed_and_set_then_selects_the_slide(calls, tmp_path):
    src, dst = tmp_path / "a.pptx", tmp_path / "b.pptx"
    group, label, vector = deckcraft.frames(src, 1)
    assert [f.kind for f in (group, *group.children, label, vector)] == [
        "group",
        "text",
        "text",
        "vector",
    ]
    assert group.children[0].bbox == pytest.approx((1, -1, 2, 4))
    deckcraft.run("set_text", src, dst, policy="editable", page=1, frame="3", text="new")
    assert calls[-1] == [
        "run",
        "--in",
        str(src),
        "--cmd",
        'slide.go={"index": 1}',
        "--cmd",
        'text.set={"id": 3, "text": "new"}',
        "--save",
        str(dst),
    ]


def test_set_text_when_cleared_or_changed_outside_then_handled(page):
    group, _ = page.load_frames()
    group.children[0].set_text("")
    assert group.children[0].text == ""
    page._document.assets[page.source["asset"]].path.write_text("only one line")
    with pytest.raises(ValueError, match="frames changed since"):
        group.children[0].set_text("x")


def frames(*items):
    return [Frame(id, "text", (0, 0, 1, 1), text=text) for id, text in items]


@pytest.mark.parametrize(
    "after, message",
    [
        ([("1", "new"), ("2", "b")], None),
        ([("1", "new\r\n"), ("2", "b")], "does not hold the new text"),
        ([("1", "new"), ("2", "new")], "also change the text of frame 2"),
        ([("2", "new"), ("3", "b")], "renumber"),
        ([("1", "new")], "renumber"),
    ],
)
def test_check_edit_when_page_read_back_then_only_target_may_change(after, message):
    before = frames(("1", "a"), ("2", "b"))
    if message is None:
        check_edit(before, frames(*after), "1", "new")
        return
    with pytest.raises(EngineFailed, match=message):
        check_edit(before, frames(*after), "1", "new")


def test_check_edit_when_frames_are_linked_then_all_may_change():
    check_edit(frames(("1", "a"), ("2", "a")), frames(("1", "n"), ("2", "n")), "1", "n")


@pytest.mark.parametrize("a, b, same", [(None, "", True), ("\n", None, True), (" ", "", False)])
def test_same_text_when_empty_then_newlines_do_not_count(a, b, same):
    assert same_text(a, b) is same


def test_designcraft_when_text_holds_soft_return_then_json_stays_whole(
    calls, tmp_path, monkeypatch
):
    story = json.dumps({"text": "one\u2028two\x85"}, ensure_ascii=False)
    monkeypatch.setitem(REPLIES, 'story.get={"story": 7}', story)
    (group,) = designcraft.frames(tmp_path / "a.idml", 1)
    assert group.children[0].text == "one\u2028two\x85"


def test_designcraft_set_text_when_text_embeds_objects_then_refused(calls, tmp_path, monkeypatch):
    monkeypatch.setitem(REPLIES, 'story.get={"story": 7}', json.dumps({"text": "a\ue00a"}))
    with pytest.raises(UnsupportedRoute, match="holds a footnote, which"):
        designcraft.run(
            "set_text",
            tmp_path / "a.idml",
            tmp_path / "b.idml",
            policy="editable",
            page=1,
            frame="2",
            text="x",
        )


def test_set_text_when_file_has_other_text_in_same_frames_then_refused(page):
    group, _ = page.load_frames()
    path = page._document.assets[page.source["asset"]].path
    path.write_text(path.read_text().swapcase())
    before = path.read_text()
    with pytest.raises(ValueError, match="frames changed since"):
        group.children[0].set_text("x")
    assert path.read_text() == before


@pytest.mark.parametrize("tag, losses", [("Note", ["unsupported"]), ("NotePreference", [])])
def test_designcraft_set_text_when_idml_has_notes_then_reports_loss(
    calls, tmp_path, monkeypatch, tag, losses
):
    monkeypatch.setitem(REPLIES, 'story.get={"story": 7}', json.dumps({"text": "Page \ue000"}))
    source = tmp_path / "a.idml"
    with zipfile.ZipFile(source, "w") as package:
        package.writestr("Stories/Story_1.xml", f'<Story><{tag} UserName="u"/></Story>')
    report = designcraft.run(
        "set_text", source, tmp_path / "b.idml", policy="editable", page=1, frame="2", text="x"
    )
    assert [loss.kind for loss in report.losses if loss.kind == "unsupported"] == losses


class ImageEngine(TextEngine):
    """Keep one image frame, 40 by 20 points, whose picture is the text of the file."""

    ids = ("p",)
    width = 40.0

    def frames(self, path, index):
        width = self.width if path.read_text() != "old" else 40.0
        return [Frame(id, "image", (0, 0, width, 20)) for id in self.ids]

    def run(self, op, src, dst, *, policy, **opts):
        with Image.open(opts["image"]) as image:
            dst.write_text(f"{image.format} {image.size} {image.getpixel((0, 0))}")
        return mcruft.Report(op, policy, self.name, "1", [dst])


@pytest.fixture
def picture(isolated, tmp_path):
    engine = ImageEngine()
    registry.register(engine)
    source = tmp_path / "in.idml"
    source.write_text("old")
    return mcruft.open(source).pages[0], engine


@pytest.mark.parametrize(
    "size, orientation, result, losses",
    [
        ((80, 40), 1, "JPEG (80, 40)", []),
        ((40, 80), 1, "JPEG (40, 80)", ["layout"]),
        ((40, 80), 6, "PNG (80, 40)", []),
        ((40, 80), 106, "JPEG (80, 40)", []),  # 100 more: in CMYK
    ],
)
def test_set_image_when_image_frame_then_replaces_upright_picture(
    picture, tmp_path, size, orientation, result, losses
):
    page, _ = picture
    exif = Image.Exif()
    exif[0x0112] = orientation % 100
    Image.new("CMYK" if orientation > 100 else "RGB", size, "white").save(
        tmp_path / "new.jpg", exif=exif
    )
    (frame,) = page.load_frames()
    report = frame.set_image(tmp_path / "new.jpg")
    edited = page._document.assets[page.source["asset"]]
    assert edited.path.read_text().startswith(result) and edited.role == "derived"
    assert [loss.kind for loss in report.losses] == losses
    assert (tmp_path / "in.idml").read_text() == "old"


def test_set_image_when_input_or_frame_unusable_then_refused(picture, tmp_path):
    page, engine = picture
    good, bad = tmp_path / "good.png", tmp_path / "bad.png"
    Image.new("RGB", (4, 2)).save(good)
    bad.write_text("nope")
    (frame,) = page.load_frames()
    with pytest.raises(ValueError, match="not a PNG or JPEG"):
        frame.set_image(bad)
    with pytest.raises(FileNotFoundError):
        frame.set_image(tmp_path / "missing.png")
    with pytest.raises(UnsupportedRoute, match="Cannot set the text of a frame of kind image"):
        frame.set_text("x")
    with pytest.raises(ValueError, match="load_frames"):
        Frame("p", "image", (0, 0, 1, 1)).set_image(good)
    engine.width = 50.0
    with pytest.raises(EngineFailed, match="change other frames"):
        frame.set_image(good)
    assert len(page._document.assets) == 1
    engine.ids = ("p", "p")
    with pytest.raises(UnsupportedRoute, match="Several frames"):
        page.load_frames()[0].set_image(good)


@pytest.mark.parametrize(
    "after",
    [
        [],
        [Frame("2", "image", (0, 0, 1, 1), text="a")],
        [Frame("1", "text", (0, 0, 1, 1), text="a")],
        [Frame("1", "image", (0, 0, 1, 1), text="b")],
        [Frame("1", "image", (0, 1, 1, 1), text="a")],
    ],
)
def test_check_layout_when_anything_differs_then_fails(after):
    before = [Frame("1", "image", (0, 0, 1, 1), text="a")]
    check_layout(before, before)
    with pytest.raises(EngineFailed):
        check_layout(before, after)


@pytest.mark.parametrize(
    "degrees, size, same",
    [(0, (2, 1), True), (90, (2, 1), True), (20, (1, 2), False), (45, (2, 1), False)],
)
def test_fills_when_frame_is_turned_then_compares_its_own_shape(degrees, size, same):
    frame = Frame("1", "image", rotated_bounds(0, 0, 40, 20, degrees), degrees)
    assert fills(size, frame) is same


def test_set_image_commands_when_run_then_name_frame_and_embed(calls, tmp_path):
    image = tmp_path / "new.png"
    image.write_bytes(b"\0")
    for engine, ext in ((deckcraft, "pptx"), (designcraft, "idml")):
        engine.run(
            "set_image",
            tmp_path / f"a.{ext}",
            tmp_path / f"b.{ext}",
            policy="editable",
            page=1,
            frame="2",
            image=image,
        )
    deck, design = calls
    assert 'slide.go={"index": 1}' in deck
    assert f'picture.change={{"path": "{image}", "ids": [2]}}' in deck
    params = {"base64": "AA==", "name": "new.png", "frame": 2}
    assert design[1] == {"command": "file.place", "params": params}


def test_set_image_when_image_damaged_or_too_large_then_value_error(picture, tmp_path, monkeypatch):
    page, _ = picture
    (frame,) = page.load_frames()
    path = tmp_path / "new.jpg"
    Image.effect_noise((60, 60), 90).save(path)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(ValueError, match="new.jpg.*decompression bomb"):
        frame.set_image(path)
    monkeypatch.undo()
    path.write_bytes(path.read_bytes()[:900])
    with pytest.raises(ValueError, match="Cannot read the image"):
        frame.set_image(path)


def test_set_image_when_in_rotated_group_then_warns_of_layout(picture, tmp_path, monkeypatch):
    page, engine = picture
    child = Frame("p", "image", (0, 0, 40, 20), 90)
    monkeypatch.setattr(
        engine, "frames", lambda *_: [Frame("g", "group", (0, 0, 9, 9), 90, children=[child])]
    )
    Image.new("RGB", (80, 40)).save(tmp_path / "new.png")
    (group,) = page.load_frames()
    report = group.children[0].set_image(tmp_path / "new.png")
    assert [loss.kind for loss in report.losses] == ["layout"]


def test_designcraft_edit_when_text_has_dollars_then_they_are_escaped(calls, tmp_path):
    source, target = tmp_path / "a.idml", tmp_path / "b$1.idml"
    designcraft.run("set_text", source, target, policy="editable", page=1, frame="2", text="$0.99")
    assert calls[-1][1]["params"] == {"story": 7, "text": "$$0.99"}
    assert calls[-1][2]["params"]["path"].endswith("b$$1.idml")
