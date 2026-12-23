# this_file: packages/mcruft/src/mcruft/frames.py
"""List the frames of a page and change their text or picture through the engine that owns the format."""

import math
import os
from collections.abc import Callable, Iterator
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from PIL import Image, ImageOps, UnidentifiedImageError

from .editing import edit_in
from .engines import registry
from .model import Frame, Page
from .ops import owner
from .report import EngineFailed, Loss, Report, UnsupportedRoute

ORIENTATION = 0x0112  # EXIF tag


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


def same_text(a: str | None, b: str | None) -> bool:
    """Compare texts; engines may omit empty text or drop empty paragraphs."""
    a, b = plain(a) or "", plain(b) or ""
    return a == b or not (a.strip("\n") or b.strip("\n"))


def check_edit(before: list[Frame], after: list[Frame], target: str, text: str) -> None:
    """Accept an edit only if it changed the target and nothing else.

    Saving can renumber frames; an id would then silently point at another frame.
    """
    old, new = list(walk(before)), list(walk(after))
    if [frame.id for frame in old] != [frame.id for frame in new]:
        raise EngineFailed(
            "Saving the edit would add, drop or renumber frames on the page, "
            "or move one off it by resizing"
        )
    previous = next(frame.text for frame in old if frame.id == target)
    for was, now in zip(old, new, strict=True):
        if was.id == target and not same_text(now.text, text):
            raise EngineFailed(
                f"Frame {target} does not hold the new text after saving: the engine ignored "
                "the edit, or the format cannot store some of its characters"
            )
        # Linked frames show the same story, so they change together.
        linked = same_text(was.text, previous) and same_text(now.text, text)
        if was.id != target and not linked and not same_text(was.text, now.text):
            raise EngineFailed(f"The edit would also change the text of frame {was.id}")


def load_frames(page: Page) -> list[Frame]:
    """Read the page's frames from its source asset into `page.frames`, with `\\n` line ends."""
    path = owner(page).assets[page.source["asset"]].path
    engine, _ = registry.route("frames", path.suffix[1:], path.suffix[1:], "editable")
    page.frames = engine.frames(path, page.source["index"])
    for frame in walk(page.frames):
        frame._page, frame.text = page, plain(frame.text)
    return page.frames


def check_layout(before: list[Frame], after: list[Frame]) -> None:
    """Accept a new image only if every frame kept its id, kind, place and text."""
    for was, now in zip_longest(walk(before), walk(after)):
        if (
            not (was and now and was.id == now.id and was.kind == now.kind)
            or not same_text(was.text, now.text)
            or any(abs(a - b) > 0.5 for a, b in zip(was.bbox, now.bbox, strict=True))
        ):
            raise EngineFailed("Replacing the image would also change other frames on the page")


def edit_frame(
    frame: Frame,
    kind: Literal["text", "image"],
    check: Callable[[list[Frame], list[Frame]], None],
    **opts: Any,
) -> Report:
    """Run `set_text` or `set_image` on a derived copy, which becomes the page's source."""
    page: Page | None = getattr(frame, "_page", None)
    if page is None or not any(frame is known for known in walk(page.frames)):
        raise ValueError("Frame is not loaded; call page.load_frames() again")
    if frame.kind != kind:
        raise UnsupportedRoute(f"Cannot set the {kind} of a frame of kind {frame.kind}")
    fmt, index = owner(page).assets[page.source["asset"]].path.suffix[1:], page.source["index"]
    op = f"set_{kind}"
    engine, _ = registry.route(op, fmt, fmt, "editable")
    loaded = page.frames
    with edit_in(page, engine.name) as path:
        before = engine.frames(path, index)
        pairs = list(zip_longest(walk(before), walk(loaded)))
        if not all(a and b and a.id == b.id and same_text(a.text, b.text) for a, b in pairs):
            raise ValueError("The frames changed since page.load_frames(); call it again")
        staged = path.with_name(f"{path.stem}-{kind}{path.suffix}")
        try:
            report = engine.run(
                op, path, staged, policy="editable", page=index, frame=frame.id, **opts
            )
            # Some CLIs succeed without changing anything, so read the page back.
            after = engine.frames(staged, index)
            check(before, after)
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)
    # Text can resize its box or run through other frames: refresh the objects callers hold.
    page.frames = loaded
    for item, fresh in zip(walk(loaded), walk(after), strict=True):
        item.bbox, item.rotation, item.text = fresh.bbox, fresh.rotation, plain(fresh.text)
    report.outputs = [owner(page).assets[page.source["asset"]].path]
    return report


def set_text(frame: Frame, text: str) -> Report:
    """Replace a frame's text in a derived copy of the asset."""
    return edit_frame(
        frame, "text", lambda before, after: check_edit(before, after, frame.id, text), text=text
    )


def fills(size: tuple[int, int], frame: Frame) -> bool:
    """Tell whether an image has the proportions of a frame, from the frame's rotated bounds."""
    angle = math.radians(frame.rotation)
    cos, sin = abs(math.cos(angle)), abs(math.sin(angle))
    if abs(cos - sin) < 0.05:
        return False  # Near 45 degrees the bounds are square, whatever the frame's shape.
    width, height = size[0] * cos + size[1] * sin, size[0] * sin + size[1] * cos
    return math.isclose(width * frame.bbox[3], height * frame.bbox[2], rel_tol=0.01)


def set_image(frame: Frame, path: Path | str) -> Report:
    """Replace the picture in an image frame, which keeps its box, in a derived copy."""
    page: Page | None = getattr(frame, "_page", None)
    if page and [item.id for item in walk(page.frames)].count(frame.id) > 1:
        raise UnsupportedRoute(f"Several frames on the page have the id {frame.id}")
    with TemporaryDirectory(prefix="mcruft-image-") as directory:
        source = path
        try:
            with Image.open(path, formats=("PNG", "JPEG")) as image:
                upright = ImageOps.exif_transpose(image)
                size = upright.size
                # DeckCraft ignores the EXIF orientation and DesignCraft applies it.
                if image.getexif().get(ORIENTATION, 1) != 1:
                    # PNG cannot hold the CMYK colours of print photos.
                    suffix = "jpg" if upright.mode == "CMYK" else "png"
                    path = Path(directory) / f"upright.{suffix}"
                    profile = image.info.get("icc_profile")
                    upright.save(path, icc_profile=profile, quality=95, subsampling=0)
        except UnidentifiedImageError as exc:
            raise ValueError(f"{source} is not a PNG or JPEG image") from exc
        except (OSError, Image.DecompressionBombError) as exc:
            if getattr(exc, "errno", None) is not None:
                raise  # A missing or unreadable file, rather than a damaged image.
            raise ValueError(f"Cannot read the image {source}: {exc}") from exc
        report = edit_frame(frame, "image", check_layout, image=Path(path).absolute())
    # Engines disagree on whether boxes in a rotated group include its rotation.
    turned = page is not None and any(
        group.rotation and any(frame is child for child in walk(group.children))
        for group in walk(page.frames)
    )
    if turned or not fills(size, frame):
        report.losses.append(Loss("layout", "the image may be stretched or cropped to fill"))
    return report
