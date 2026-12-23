# this_file: packages/mcruft_figcraft/tests/test_figcraft.py
"""Check the figcraft routes with the real CLI."""

import json

import mcruft
import pytest
from mcruft import EngineFailed
from mcruft.engines.cli import run_cli
from mcruft_figcraft import SOURCES, engine
from pypdf import PdfReader

pytestmark = pytest.mark.skipif(not engine.available(), reason="figcraft-cli not installed")


def build(path, frames):
    """Create one canvas page per list of (name, width, height); names may repeat."""
    commands, node = [], 1
    for number, page in enumerate(frames):
        if number:
            commands.append({"command": "page.add", "params": {"name": "Page 1"}})
            node += 1
        for name, width, height in page:
            node += 1
            size = {"x": 0, "y": 0, "width": width, "height": height}
            commands.append({"command": "frame.create", "params": {"name": name, **size}})
            text = {"parent": node, "x": 5, "y": 5, "text": f"{name}{width}"}
            commands.append({"command": "text.create", "params": text})
            node += 1
    script = path.with_suffix(".json")
    script.write_text(json.dumps(commands))
    run_cli([engine.binary(), "run", script, "--out", path])
    return path


@pytest.mark.parametrize("suffix", SOURCES)
def test_frames_when_names_repeat_across_pages_then_each_is_a_page(tmp_path, suffix):
    source = build(tmp_path / "in.figcraft", [[("A", 200, 100), ("B", 120, 90)], [("A", 300, 80)]])
    if suffix != "figcraft":
        mcruft.convert_editable(source, tmp_path / f"in.{suffix}")
        source = tmp_path / f"in.{suffix}"
    doc = mcruft.open(source)
    assert [page.size for page in doc.pages] == [(200, 100), (120, 90), (300, 80)]
    dst = tmp_path / "out.pdf"
    doc.export(dst, policy="editable", pages=[2, 0, 2])
    pages = PdfReader(dst).pages
    assert [p.extract_text().strip() for p in pages] == ["A300", "A200", "A300"]
    assert [float(p.mediabox.width) for p in pages] == [300, 200, 300]


def test_convert_when_file_has_no_frames_then_fails_clearly(tmp_path):
    source = build(tmp_path / "in.figcraft", [[]])
    assert mcruft.open(source).pages == []
    with pytest.raises(EngineFailed, match="no top-level frames"):
        mcruft.convert_editable(source, tmp_path / "out.pdf")
