# this_file: packages/mcruft_effectcraft/tests/test_effectcraft.py
"""Check the effectcraft routes with the real CLI."""

import json

import mcruft
import pytest
from mcruft import EngineFailed
from mcruft.engines.cli import run_cli
from mcruft_effectcraft import engine
from PIL import Image

pytestmark = pytest.mark.skipif(not engine.available(), reason="effectcraft-cli not installed")


def test_composition_when_added_then_gives_stills_and_video(tmp_path):
    image, project = tmp_path / "in.png", tmp_path / "in.ecproj"
    Image.new("RGB", (64, 48), "blue").save(image)
    run_cli(
        [
            engine.binary(),
            "--empty",
            "run",
            "file.import",
            json.dumps({"paths": [str(image)]}),
            "file.newCompFromSelection",
            "{}",
            "--save-as",
            project,
        ]
    )
    doc = mcruft.new()
    media = doc.add_media(project)
    assert media.kind == "video" and media.duration_s > 0
    pages = doc.keyframes_to_pages(media, [0, media.duration_s / 2])
    assert [page.size for page in pages] == [(64, 48)] * 2
    pages[1].render(tmp_path / "still.png", dpi=72)
    with Image.open(tmp_path / "still.png") as still:
        assert still.convert("RGB").getpixel((32, 24))[2] > 200
    report = mcruft.convert_fidelity(project, tmp_path / "out.mp4")
    assert report.outputs[0].stat().st_size > 0


def test_probe_when_project_has_no_composition_then_engine_failed(tmp_path):
    project = tmp_path / "in.ecproj"
    run_cli([engine.binary(), "--empty", "run", "project.summary", "{}", "--save-as", project])
    with pytest.raises(EngineFailed, match="no active composition"):
        engine.probe(project)
