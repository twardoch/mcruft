# this_file: packages/mcruft/tests/test_frames.py
"""Check frame listing and text replacement without any product CLI."""

import json
import zipfile

import mcruft
import pytest
from mcruft import EngineFailed, Frame, UnsupportedRoute
from mcruft.engines import registry
from mcruft.frames import check_edit, rotated_bounds, same_text
from mcruft_deckcraft import engine as deckcraft
from mcruft_designcraft import engine as designcraft

from .fakes import Fake


class TextEngine(Fake):
    """Keep one text per line of a `.idml` file; line `!` ignores edits, as some CLIs do."""

    name = "designcraft"  # `edit_in` accepts only known products

    def __init__(self):
        super().__init__(
            *[(op, "idml", "idml", "editable") for op in ("inspect", "frames", "set_text")]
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
    assert calls[-1][3:] == [
        "--cmd",
        'story.setText={"story": 7, "text": "x"}',
        "--cmd",
        f'{save}={{"path": "{dst}"}}',
    ]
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
