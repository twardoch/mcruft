# this_file: packages/mcruft/src/mcruft/model.py
"""The document model: assets, pages, frames and embedded media."""

from __future__ import annotations

import mimetypes
from collections.abc import Sequence
from contextlib import AbstractContextManager
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypedDict
from uuid import uuid4

from .report import Policy, Report


class PageSource(TypedDict):
    """Where a page comes from: an asset id and a 0-based page index in it."""

    asset: str
    index: int


def identifier() -> str:
    """Return a new unique id for an asset, page or media item."""
    return uuid4().hex


def timestamp() -> str:
    """Return the current UTC time in ISO 8601 form."""
    return datetime.now(UTC).isoformat()


@dataclass
class Asset:
    """A referenced file, its checksum and (for derived files) how it was produced."""

    id: str
    path: Path
    media_type: str
    sha256: str
    role: Literal["source", "derived", "preview"] = "source"
    derived_from: str | None = None
    via: dict[str, str | None] | None = None


@dataclass
class Frame:
    """An item placed on a page.

    `bbox` is the axis-aligned (x, y, w, h) in points from the page's top left; `rotation` is
    clockwise. Children of groups can deviate: DeckCraft gives them in the group's own
    coordinates, and DesignCraft leaves out the group's rotation.
    """

    id: str
    kind: Literal["text", "vector", "image", "media", "group"]
    bbox: tuple[float, float, float, float]
    rotation: float = 0
    asset: str | None = None
    text: str | None = None
    children: list[Frame] = field(default_factory=list)
    time: tuple[float, float] | None = None

    if TYPE_CHECKING:
        # Set by Page.load_frames. Not a real field, for the same reason as Page._document.
        _page: Page | None = field(init=False)

    def set_text(self, text: str) -> Report:
        """Replace the whole text; the page then uses an edited copy of its asset."""
        from .frames import set_text

        return set_text(self, text)

    def set_image(self, path: Path | str) -> Report:
        """Replace the picture with a PNG or JPEG file; the frame keeps its box."""
        from .frames import set_image

        return set_image(self, path)


@dataclass
class Page:
    """One page: a view of a page inside a source asset."""

    id: str
    size: tuple[float, float]
    source: PageSource
    preview: str | None = None
    frames: list[Frame] = field(default_factory=list)

    if TYPE_CHECKING:
        # Set by Document. Not a real field: asdict() and == must not follow the back-reference.
        _document: Document | None = field(init=False)

    def render(self, path: Path | str, dpi: int = 150) -> Report:
        """Rasterize this page to one PNG file."""
        from .ops import render

        return render(self, path, dpi)

    def load_frames(self) -> list[Frame]:
        """Read this page's frames from its source asset into `frames` and return them."""
        from .frames import load_frames

        return load_frames(self)

    def place_media(self, media: Media, rect: tuple[float, float, float, float]) -> Report:
        """Embed a video or audio item on this slide at (x, y, w, h) in points."""
        from .media import place_media

        return place_media(self, media, rect)

    def edit_in(self, engine: str) -> AbstractContextManager[Path]:
        """Yield a working file to edit; a changed file becomes this page's new source."""
        from .editing import edit_in

        return edit_in(self, engine)


@dataclass
class Media:
    """A video or audio asset carried by the document."""

    id: str
    asset: str
    kind: Literal["video", "audio"]
    duration_s: float


@dataclass
class Document:
    """An ordered set of pages over shared assets; `path` is set once saved or loaded."""

    meta: dict[str, str] = field(
        default_factory=lambda: {"title": "", "created": timestamp(), "modified": timestamp()}
    )
    assets: dict[str, Asset] = field(default_factory=dict)
    pages: list[Page] = field(default_factory=list)
    media: list[Media] = field(default_factory=list)
    path: Path | None = None

    def __post_init__(self) -> None:
        """Give every page a reference back to this document."""
        for page in self.pages:
            page._document = self

    def add_file(self, path: Path | str) -> list[Page]:
        """Append every page of a file; saved documents copy it into the package."""
        from .engines.registry import inspect_file
        from .package import copy_asset, digest

        path = Path(path).absolute()
        sizes = inspect_file(path)
        asset = Asset(
            identifier(),
            path,
            mimetypes.guess_type(path)[0] or "application/octet-stream",
            digest(path),
        )
        if self.path is not None:
            asset.path = copy_asset(asset, self.path)
        pages = [
            Page(identifier(), size, {"asset": asset.id, "index": i})
            for i, size in enumerate(sizes)
        ]
        self.assets[asset.id] = asset
        self.pages.extend(pages)
        self.__post_init__()
        return pages

    def add_media(self, path: Path | str) -> Media:
        """Attach a video or audio file; it gets no page of its own."""
        from .media import add_media

        return add_media(self, path)

    def keyframes_to_pages(self, media: Media, times: Sequence[float]) -> list[Page]:
        """Append stills of a video, taken at `times` in seconds, as image pages."""
        from .media import keyframes_to_pages

        return keyframes_to_pages(self, media, times)

    def pages_to_keyframes(
        self,
        path: Path | str,
        *,
        seconds: float | Sequence[float] = 5,
        pages: list[int] | None = None,
        fps: int = 30,
        dpi: int = 150,
    ) -> Report:
        """Write a silent video of the selected pages; `seconds` applies to all or to each."""
        from .media import pages_to_keyframes

        return pages_to_keyframes(self, path, seconds=seconds, pages=pages, fps=fps, dpi=dpi)

    def remove_pages(self, indexes: list[int]) -> None:
        """Drop pages by 0-based index; their assets stay in the document."""
        if any(i < 0 or i >= len(self.pages) for i in indexes):
            raise IndexError("Page index out of range")
        self.pages[:] = [p for i, p in enumerate(self.pages) if i not in set(indexes)]

    def move_page(self, i: int, to: int) -> None:
        """Move page `i` so that it ends up at index `to`."""
        if not (0 <= i < len(self.pages) and 0 <= to < len(self.pages)):
            raise IndexError("Page index out of range")
        self.pages.insert(to, self.pages.pop(i))

    def split(self) -> list[Document]:
        """Return one independent, unsaved document per page."""
        return [
            Document(
                deepcopy(self.meta),
                deepcopy(self.assets),
                [deepcopy(page, {id(self): None})],
                deepcopy(self.media),
            )
            for page in self.pages
        ]

    def save(self, path: Path | str | None = None, previews: bool = False) -> Report:
        """Write the package folder, optionally with single-page PDF previews."""
        from .package import save

        return save(self, path, previews=previews)

    def refresh(self) -> Report:
        """Re-hash assets edited outside mcruft and drop their stale previews."""
        from .package import refresh

        return refresh(self)

    def export(
        self,
        path: Path | str,
        *,
        policy: Policy,
        pages: list[int] | None = None,
        fonts: str | None = None,
        dpi: int = 150,
    ) -> Report:
        """Export selected pages to PDF, PNG, SVG or PPTX under one policy."""
        from .ops import export

        return export(self, path, policy=policy, pages=pages, fonts=fonts, dpi=dpi)


def merge(docs: list[Document]) -> Document:
    """Concatenate copies of several documents, giving every object a fresh id."""
    result = Document()
    for doc in docs:
        copy = deepcopy(doc)
        mapping = {key: identifier() for key in copy.assets}
        for key, asset in copy.assets.items():
            asset.id = mapping[key]
            asset.derived_from = (
                mapping.get(asset.derived_from) if asset.derived_from is not None else None
            )
            result.assets[asset.id] = asset
        for page in copy.pages:
            page.id = identifier()
            page.source["asset"] = mapping[page.source["asset"]]
            page.preview = mapping.get(page.preview) if page.preview is not None else None
        for media in copy.media:
            media.id, media.asset = identifier(), mapping[media.asset]
        result.pages.extend(copy.pages)
        result.media.extend(copy.media)
    result.__post_init__()
    return result
