# this_file: packages/mcruft/tests/test_media.py
"""Check media operations without any product CLI."""

import json
import tempfile
from pathlib import Path

import mcruft
import pytest
from mcruft import EngineFailed, Frame, UnsupportedRoute
from mcruft.engines import registry
from mcruft_deckcraft import engine as deckcraft
from mcruft_filmcraft import TICKS_PER_SECOND
from mcruft_filmcraft import engine as filmcraft
from PIL import Image

from .fakes import Fake


class MediaEngine(Fake):
    """Probe, still, video and slide routes; `lazy` makes each one skip its work."""

    name = "deckcraft"  # `edit_in` accepts only known products
    lazy = False
    warned = ()

    def __init__(self):
        super().__init__(
            ("probe", "mp4", "mp4", "editable"),
            ("probe", "wav", "wav", "editable"),
            ("export_stills", "mp4", "png", "fidelity"),
            ("build_video", "png", "mp4", "fidelity"),
            ("inspect", "pptx", "pptx", "editable"),
            ("place_media", "pptx", "pptx", "editable"),
        )

    def probe(self, path):
        return ("video" if path.suffix == ".mp4" else "audio"), 3.0

    def inspect(self, path):
        return [(960, 540)]

    def frames(self, path, index):
        return [Frame(str(n), "media", (0, 0, 1, 1)) for n in range(path.read_text().count("+"))]

    def run(self, op, src, dst, *, policy, **opts):
        self.calls.append((op, opts))
        outputs = [dst]
        if op == "export_stills":
            times = opts["times"][: 1 if self.lazy else None]
            outputs = [dst.with_name(f"{dst.stem}-{n}.png") for n in range(len(times))]
            for path in outputs:
                Image.new("RGB", (32, 24)).save(path)
        elif op == "build_video":
            self.frames_seen = [Image.open(path).convert("RGB") for path in opts["images"]]
            dst.write_text("video")
        else:
            dst.write_text(src.read_text() + "+" * (not self.lazy))
        return mcruft.Report(op, policy, self.name, "1", outputs, warnings=self.warned)


@pytest.fixture
def engine(isolated):
    engine = MediaEngine()
    registry.register(engine)
    return engine


def video(tmp_path, name="clip.mp4"):
    path = tmp_path / name
    path.write_text("media")
    return path


@pytest.mark.parametrize("saved", [False, True])
def test_keyframes_when_times_given_then_appends_derived_pages(engine, tmp_path, saved):
    doc = mcruft.new()
    if saved:
        doc.save(tmp_path / "doc.mcruft")
    media = doc.add_media(video(tmp_path))
    pages = doc.keyframes_to_pages(media, [2, 0])
    assert doc.pages == pages and [page.size for page in pages] == [(32, 24)] * 2
    asset = doc.assets[pages[0].source["asset"]]
    assert (asset.role, asset.derived_from) == ("derived", media.asset)
    assert asset.path.is_relative_to(tmp_path / "doc.mcruft/derived") is saved
    assert doc.assets[media.asset].path.is_relative_to(tmp_path / "doc.mcruft/assets") is saved
    assert pages[0].render(tmp_path / "still.png").outputs == [tmp_path / "still.png"]


def test_keyframes_when_request_is_invalid_then_document_is_unchanged(engine, tmp_path):
    doc = mcruft.new()
    media, sound = doc.add_media(video(tmp_path)), doc.add_media(video(tmp_path, "a.wav"))
    for item, times in ((media, []), (media, [3.0]), (media, [-1]), (sound, [0])):
        with pytest.raises(ValueError):
            doc.keyframes_to_pages(item, times)
    with pytest.raises(ValueError, match="belong"):
        mcruft.new().keyframes_to_pages(media, [0])
    engine.lazy = True
    with pytest.raises(EngineFailed, match="wrote 1 stills of 2"):
        doc.keyframes_to_pages(media, [0, 1])
    assert doc.pages == []


def test_add_media_when_file_is_unusable_then_refused(engine, tmp_path):
    with pytest.raises(FileNotFoundError):
        mcruft.new().add_media(tmp_path / "absent.mp4")
    with pytest.raises(UnsupportedRoute):
        mcruft.new().add_media(video(tmp_path, "clip.xyz"))
    with pytest.raises(UnsupportedRoute, match="cannot probe"):
        mcruft.Engine.probe(engine, tmp_path / "clip.xyz")


def test_pages_to_keyframes_when_sizes_differ_then_letterboxes_and_reports(engine, tmp_path):
    doc = mcruft.new()
    for name, size in (("a", (21, 10)), ("b", (10, 10))):
        Image.new("RGB", size, "red").save(tmp_path / f"{name}.png")
        doc.add_file(tmp_path / f"{name}.png")
    dst = tmp_path / "out.mp4"
    report = doc.pages_to_keyframes(dst, seconds=2, pages=[0, 1, 0], dpi=72)
    opts = engine.calls[-1][1]
    assert (opts["durations"], opts["size"], opts["fps"]) == ([2, 2, 2], (22, 10), 30)
    assert [image.size for image in engine.frames_seen] == [(22, 10)] * 3
    assert engine.frames_seen[1].getpixel((0, 5)) == (255, 255, 255)
    assert engine.frames_seen[1].getpixel((11, 5)) == (255, 0, 0)
    assert [(loss.kind, loss.page) for loss in report.losses] == [("layout", 1)]
    assert (report.outputs, report.op, dst.read_text()) == ([dst], "pages_to_keyframes", "video")
    for bad in ({"seconds": [1]}, {"seconds": 0}, {"seconds": float("inf")}, {"fps": 0}):
        with pytest.raises(ValueError):
            doc.pages_to_keyframes(dst, **bad)


def test_place_media_when_slide_edited_then_checks_the_result(engine, tmp_path):
    doc = mcruft.open(video(tmp_path, "deck.pptx"))
    media = doc.add_media(video(tmp_path))
    report = doc.pages[0].place_media(media, (1, 2, 3, 4))
    edited = doc.assets[doc.pages[0].source["asset"]]
    assert edited.path.read_text() == "media+" and report.outputs == [edited.path]
    engine.lazy = True
    with pytest.raises(EngineFailed, match="did not place the video"):
        doc.pages[0].place_media(media, (1, 2, 3, 4))
    assert doc.assets[doc.pages[0].source["asset"]] is edited
    with pytest.raises(ValueError, match="positive"):
        doc.pages[0].place_media(media, (0, 0, 0, 4))
    with pytest.raises(ValueError, match="belong"):
        mcruft.open(tmp_path / "deck.pptx").pages[0].place_media(media, (0, 0, 1, 1))


def test_deckcraft_place_media_when_called_then_selects_the_slide(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(deckcraft, "call", lambda args, report: calls.append(args))
    monkeypatch.setattr(deckcraft, "version", lambda: "99.0.0")
    src, dst, clip = tmp_path / "a.pptx", tmp_path / "b.pptx", tmp_path / "c.wav"
    opts = {"page": 2, "media": clip, "kind": "audio", "rect": (1, 2, 3, 4)}
    deckcraft.run("place_media", src, dst, policy="editable", **opts)
    assert calls[0][4] == 'slide.go={"index": 2}'
    assert calls[0][6] == f'insert.audio={{"path": "{clip}", "rect": [1, 2, 3, 4]}}'


@pytest.fixture
def scripts(monkeypatch):
    """Record the FilmCraft scripts and create the files they export."""
    recorded = []

    def call(args, report=None):
        steps = [json.loads(line) for line in Path(args[1]).read_text().splitlines()]
        recorded.append(steps)
        for step in steps:
            if step["id"].startswith("file.export"):
                Path(step["params"]["path"]).touch()

    monkeypatch.setattr(filmcraft, "call", call)
    monkeypatch.setattr(filmcraft, "version", lambda: "99.0.0")
    return recorded


def test_filmcraft_stills_when_exported_then_times_are_ticks(scripts, tmp_path):
    src, dst = tmp_path / "a.mp4", tmp_path / "s.png"
    report = filmcraft.run("export_stills", src, dst, policy="fidelity", times=[1.5, 0])
    assert report.outputs == [tmp_path / "s-0000.png", tmp_path / "s-0001.png"]
    times = [step["params"]["time"] for step in scripts[0][2:]]
    assert times == [TICKS_PER_SECOND * 3 // 2, 0]


def test_filmcraft_video_when_built_then_images_follow_each_other(scripts, tmp_path):
    images = [tmp_path / "a.png", tmp_path / "b.png"]
    opts = {"images": images, "durations": [0.5, 2], "fps": 25, "size": (64, 48)}
    filmcraft.run("build_video", images[0], tmp_path / "v.mp4", policy="fidelity", **opts)
    places = [step["params"] for step in scripts[0] if step["id"] == "timeline.place"]
    assert [(p["item"], p["seconds"], p["duration"]["seconds"]) for p in places] == [
        (1, 0, 0.5),
        (2, 0.5, 2),
    ]


def test_filmcraft_when_no_file_is_written_then_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(filmcraft, "call", lambda args, report=None: "")
    monkeypatch.setattr(filmcraft, "version", lambda: "99.0.0")
    with pytest.raises(EngineFailed, match="no output for s-0000.png"):
        filmcraft.run(
            "export_stills", tmp_path / "a.mp4", tmp_path / "s.png", policy="fidelity", times=[0]
        )


@pytest.mark.parametrize(
    "info, expected",
    [
        ({"kind": "Movie", "duration": TICKS_PER_SECOND}, ("video", 1.0)),
        ({"kind": "Still", "duration": 1}, UnsupportedRoute),
        (None, EngineFailed),
    ],
)
def test_filmcraft_probe_when_answered_then_maps_kind(tmp_path, monkeypatch, info, expected):
    monkeypatch.setattr(filmcraft, "call", lambda args: json.dumps({"info": info}))
    if isinstance(expected, tuple):
        assert filmcraft.probe(tmp_path / "a.mp4") == expected
    else:
        with pytest.raises(expected):
            filmcraft.probe(tmp_path / "a.mp4")


@pytest.mark.parametrize("saved", [False, True])
def test_keyframes_when_engine_fails_then_leaves_no_files(engine, tmp_path, monkeypatch, saved):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    doc = mcruft.new()
    if saved:
        doc.save(tmp_path / "doc.mcruft")
    media, engine.lazy = doc.add_media(video(tmp_path)), True
    with pytest.raises(EngineFailed):
        doc.keyframes_to_pages(media, [0, 1])
    folder = tmp_path / ("doc.mcruft/derived" if saved else "temp")
    assert list(folder.iterdir()) == []


def test_keyframes_when_engine_warns_then_warning_is_issued(engine, tmp_path):
    doc = mcruft.new()
    media, engine.warned = doc.add_media(video(tmp_path)), ["footage is offline"]
    with pytest.warns(UserWarning, match="footage is offline"):
        doc.keyframes_to_pages(media, [0])


def test_pages_to_keyframes_when_shape_matches_then_scaling_is_no_loss(engine, tmp_path):
    doc = mcruft.new()
    for name, size in (("a", (301, 201)), ("b", (602, 402))):
        Image.new("RGB", size).save(tmp_path / f"{name}.png")
        doc.add_file(tmp_path / f"{name}.png")
    assert doc.pages_to_keyframes(tmp_path / "out.mp4", dpi=72).losses == []
