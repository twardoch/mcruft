# this_file: packages/mcruft_filmcraft/tests/test_filmcraft.py
"""Round trips between pages and video with the real FilmCraft (and DeckCraft) CLI."""

import wave

import mcruft
import pytest
from mcruft import EngineFailed, UnsupportedRoute
from mcruft_deckcraft import engine as deckcraft
from mcruft_filmcraft import engine
from PIL import Image
from pptx import Presentation

pytestmark = pytest.mark.skipif(not engine.available(), reason="filmcraft-cli not installed")
COLOURS = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]


@pytest.fixture
def slideshow(tmp_path):
    doc = mcruft.new()
    for n, colour in enumerate(COLOURS):
        image = tmp_path / f"{n}.png"
        Image.new("RGB", (65, 48), colour).save(image)
        doc.add_file(image)
    video = tmp_path / "show.mp4"
    report = doc.pages_to_keyframes(video, seconds=[0.5, 1.5, 1], dpi=72)
    assert report.outputs == [video] and not any(loss.kind == "layout" for loss in report.losses)
    return doc, video


def dominant(path):
    with Image.open(path) as image:
        pixel = image.convert("RGB").getpixel((image.width // 2, image.height // 2))
    return tuple(255 if value > 128 else 0 for value in pixel)


def test_video_round_trip_when_pages_have_durations_then_stills_match(slideshow, tmp_path):
    doc, video = slideshow
    media = doc.add_media(video)
    assert media.kind == "video" and media.duration_s == pytest.approx(3, abs=0.05)
    pages = doc.keyframes_to_pages(media, [2.5, 0.0, 0.45, 0.55, 1.95])
    paths = [doc.assets[page.source["asset"]].path for page in pages]
    assert [dominant(path) for path in paths] == [COLOURS[n] for n in (2, 0, 0, 1, 1)]
    assert pages[0].size == (66, 48)
    doc.save(tmp_path / "show.mcruft")
    loaded = mcruft.open(tmp_path / "show.mcruft")
    assert len(loaded.pages) == 8 and loaded.media[0].duration_s == media.duration_s


def test_probe_when_audio_image_or_broken_then_reports_it(tmp_path):
    sound = tmp_path / "a.wav"
    with wave.open(str(sound), "wb") as stream:
        stream.setparams((1, 2, 8000, 4000, "NONE", ""))
        stream.writeframes(bytes(8000))
    assert engine.probe(sound) == ("audio", pytest.approx(0.5))
    image = tmp_path / "a.png"
    Image.new("RGB", (8, 8)).save(image)
    with pytest.raises(UnsupportedRoute):
        engine.probe(image)
    broken = tmp_path / "a.mp4"
    broken.write_bytes(b"not a video")
    with pytest.raises(EngineFailed):
        engine.probe(broken)


@pytest.mark.skipif(not deckcraft.available(), reason="deckcraft-cli not installed")
def test_place_media_when_slide_given_then_only_that_slide_gets_video(slideshow, tmp_path):
    source = tmp_path / "deck.pptx"
    deck = Presentation()
    for _ in range(2):
        deck.slides.add_slide(deck.slide_layouts[6])
    deck.save(source)
    doc = mcruft.open(source)
    media = doc.add_media(slideshow[1])
    doc.pages[1].place_media(media, (40, 30, 200, 100))
    (frame,) = doc.pages[1].load_frames()
    assert frame.kind == "media" and frame.bbox == pytest.approx((40, 30, 200, 100))
    assert doc.pages[0].load_frames() == []
    edited = Presentation(doc.assets[doc.pages[1].source["asset"]].path)
    names = [part.partname for part in edited.part.package.iter_parts()]
    assert any(name.endswith(".mp4") for name in names), "the video must travel with the deck"
