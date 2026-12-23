# this_file: packages/mcruft/src/mcruft/frames.py
"""List the frames of a page and change their text through the engine that owns the format."""

import math
import os
from collections.abc import Iterator

from .editing import edit_in
from .engines import registry
from .model import Frame, Page
from .ops import owner
from .report import EngineFailed, Report, UnsupportedRoute


def rotated_bounds(
    x: float, y: float, width: float, height: float, degrees: float
) -> tuple[float, float, float, float]:
    """Return the axis-aligned (x, y, w, h) of a box rotated around its centre."""
    cos, sin = abs(math.cos(math.radians(degrees))), abs(math.sin(math.radians(degrees)))
    w, h = width * cos + height * sin, width * sin + height * cos
    return x + (width - w) / 2, y + (height - h) / 2, w, h


def walk(frames: list[Frame]) -> Iterator[Frame]:
    """Yield frames depth first, including the children of groups."""
    for frame in frames:
        yield frame
        yield from walk(frame.children)


def plain(text: str | None) -> str | None:
    """Fold line endings, so that engines may store paragraph breaks their own way."""
    return text and text.replace("\r\n", "\n").replace("\r", "\n")


def load_frames(page: Page) -> list[Frame]:
    """Read the page's frames from its source asset into `page.frames`, with `\\n` line ends."""
    path = owner(page).assets[page.source["asset"]].path
    engine, _ = registry.route("frames", path.suffix[1:], path.suffix[1:], "editable")
    page.frames = engine.frames(path, page.source["index"])
    for frame in walk(page.frames):
        frame._page, frame.text = page, plain(frame.text)
    return page.frames


def set_text(frame: Frame, text: str) -> Report:
    """Replace a frame's text in a derived copy of the asset, which becomes the page's source."""
    page: Page | None = getattr(frame, "_page", None)
    if page is None or not any(frame is known for known in walk(page.frames)):
        raise ValueError("Frame is not loaded; call page.load_frames() again")
    if frame.kind != "text":
        raise UnsupportedRoute(f"Cannot set the text of a frame of kind {frame.kind}")
    fmt, index = owner(page).assets[page.source["asset"]].path.suffix[1:], page.source["index"]
    engine, _ = registry.route("set_text", fmt, fmt, "editable")
    loaded = page.frames
    with edit_in(page, engine.name) as path:
        staged = path.with_name(f"{path.stem}-text{path.suffix}")
        try:
            report = engine.run(
                "set_text", path, staged, policy="editable", page=index, frame=frame.id, text=text
            )
            # Some CLIs succeed without changing anything, so read the text back.
            current = {item.id: item for item in walk(engine.frames(staged, index))}
            if frame.id not in current or plain(current[frame.id].text) != plain(text):
                raise EngineFailed(f"{engine.name} did not change the text of frame {frame.id}")
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)
    # Text can resize its box or run through other frames: refresh the objects callers hold.
    page.frames = loaded
    for item in walk(loaded):
        fresh = current[item.id]
        item.bbox, item.rotation, item.text = fresh.bbox, fresh.rotation, plain(fresh.text)
    report.outputs = [owner(page).assets[page.source["asset"]].path]
    return report
