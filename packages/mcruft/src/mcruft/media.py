# this_file: packages/mcruft/src/mcruft/media.py
"""Move between time-based media and pages: stills, slideshows and media on slides."""

import mimetypes
import os
import tempfile
import warnings
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, ImageOps

from .editing import edit_in
from .engines import registry
from .frames import walk
from .model import Asset, Document, Media, Page, identifier
from .ops import owner
from .package import copy_asset, digest, member
from .page_ops import destination, joined, on_pages, png_pages
from .report import EngineFailed, Loss, Report


def add_media(doc: Document, path: Path | str) -> Media:
    """Attach a video or audio file; saved documents copy it into the package."""
    path = Path(path).absolute()
    if not path.is_file():
        raise FileNotFoundError(path)
    fmt = path.suffix[1:]
    engine, _ = registry.route("probe", fmt, fmt, "editable")
    kind, duration = engine.probe(path)
    media_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    asset = Asset(identifier(), path, media_type, digest(path))
    if doc.path is not None:
        asset.path = copy_asset(asset, doc.path)
    media = Media(identifier(), asset.id, kind, duration)
    doc.assets[asset.id] = asset
    doc.media.append(media)
    return media


def keyframes_to_pages(doc: Document, media: Media, times: Sequence[float]) -> list[Page]:
    """Append one image page per time in seconds, in the given order."""
    if not any(media is known for known in doc.media):
        raise ValueError("Media must belong to the document")
    if media.kind != "video":
        raise ValueError("Only video has frames to turn into pages")
    if not times:
        raise ValueError("Give at least one time")
    # Engines render black past the end instead of failing.
    if any(not 0 <= time < media.duration_s for time in times):
        raise ValueError(f"Times must be at least 0 and less than {media.duration_s} seconds")
    source = doc.assets[media.asset].path
    engine, _ = registry.route("export_stills", source.suffix[1:], "png", "fidelity")
    folder = member(doc.path, "derived") if doc.path else None
    if folder is None:
        folder = Path(tempfile.mkdtemp(prefix="mcruft-stills-"))
    folder.mkdir(parents=True, exist_ok=True)
    stills = folder / f"{identifier()}.png"
    try:
        report = engine.run("export_stills", source, stills, policy="fidelity", times=list(times))
        if len(report.outputs) != len(times):
            raise EngineFailed(f"{engine.name} wrote {len(report.outputs)} stills of {len(times)}")
    except Exception:
        for path in folder.glob(f"{stills.stem}*"):
            path.unlink()
        if doc.path is None:
            folder.rmdir()
        raise
    for warning in report.warnings:
        warnings.warn(warning, UserWarning, stacklevel=3)
    via = {
        "engine": report.engine,
        "engine_version": report.engine_version,
        "op": "export_stills",
        "policy": "fidelity",
    }
    pages = []
    for path in report.outputs:
        size = registry.inspect_file(path)[0]
        asset = Asset(identifier(), path, "image/png", digest(path), "derived", media.asset, via)
        doc.assets[asset.id] = asset
        pages.append(Page(identifier(), size, {"asset": asset.id, "index": 0}))
    doc.pages.extend(pages)
    doc.__post_init__()
    return pages


def pages_to_keyframes(
    doc: Document,
    path: Path | str,
    *,
    seconds: float | Sequence[float],
    pages: list[int] | None,
    fps: int,
    dpi: int,
) -> Report:
    """Write a silent video that shows each selected page for its number of seconds."""
    from .engines.cli import page_indexes

    selected = [doc.pages[i] for i in page_indexes(pages, len(doc.pages))]
    durations = [seconds] * len(selected) if isinstance(seconds, int | float) else list(seconds)
    if len(durations) != len(selected):
        raise ValueError(f"Got {len(durations)} durations for {len(selected)} pages")
    if fps <= 0 or any(not 1 / fps <= duration < float("inf") for duration in durations):
        raise ValueError("Every page must be shown for at least one video frame")
    dst = destination(path, doc)
    engine, _ = registry.route("build_video", "png", dst.suffix[1:], "fidelity")
    with tempfile.TemporaryDirectory(dir=dst.parent) as directory:
        reports, images = png_pages(doc, selected, Path(directory) / "page.png", dpi)
        with Image.open(images[0]) as first:
            # H.264 needs even dimensions. The first page sets the frame size.
            size = (first.width + first.width % 2, first.height + first.height % 2)
        resized = [fit(image, size) for image in images]
        video = Path(directory) / f"video{dst.suffix}"
        report = engine.run(
            "build_video",
            images[0],
            video,
            policy="fidelity",
            images=images,
            durations=durations,
            fps=fps,
            size=size,
        )
        padded = [n for n, changed in enumerate(resized) if changed]
        report.losses += on_pages(
            [Loss("layout", "page fitted onto the first page's shape")], padded
        )
        os.replace(video, dst)
    return joined("pages_to_keyframes", "fidelity", [*reports, report], [dst])


def fit(path: Path, size: tuple[int, int]) -> bool:
    """Scale an image onto a white canvas of `size`; return whether its proportions differ."""
    with Image.open(path) as image:
        contained = ImageOps.contain(image.convert("RGBA"), size, Image.Resampling.LANCZOS)
    # Rounding can leave one pixel of padding, which is not a change worth reporting.
    differs = any(b - a > 1 for a, b in zip(contained.size, size, strict=True))
    canvas = Image.new("RGBA", size, "white")
    corner = ((size[0] - contained.width) // 2, (size[1] - contained.height) // 2)
    canvas.alpha_composite(contained, corner)
    canvas.convert("RGB").save(path)
    return differs


def place_media(page: Page, media: Media, rect: tuple[float, float, float, float]) -> Report:
    """Embed media on a slide at (x, y, w, h) in points, in a derived copy of the deck."""
    doc = owner(page)
    if not any(media is known for known in doc.media):
        raise ValueError("Media must belong to the page's document")
    if rect[2] <= 0 or rect[3] <= 0:
        raise ValueError("Media needs a positive width and height")
    fmt, index = doc.assets[page.source["asset"]].path.suffix[1:], page.source["index"]
    engine, _ = registry.route("place_media", fmt, fmt, "editable")

    def count(path: Path) -> int:
        return sum(frame.kind == "media" for frame in walk(engine.frames(path, index)))

    with edit_in(page, engine.name) as path:
        staged = path.with_name(f"{path.stem}-media{path.suffix}")
        try:
            report = engine.run(
                "place_media",
                path,
                staged,
                policy="editable",
                page=index,
                media=doc.assets[media.asset].path,
                kind=media.kind,
                rect=rect,
            )
            if count(staged) != count(path) + 1:
                raise EngineFailed(f"{engine.name} did not place the {media.kind}")
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)
    report.outputs = [doc.assets[page.source["asset"]].path]
    return report
