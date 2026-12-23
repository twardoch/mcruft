# this_file: packages/mcruft_figcraft/src/mcruft_figcraft/__init__.py
"""mcruft engine for FigCraft, driven through `figcraft-cli`."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from mcruft.engines.document import DocumentEngine
from mcruft.engines.lib import engine as lib
from mcruft.report import EngineFailed, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-figcraft")


SOURCES = ("figcraft", "fig", "penpot")


class FigcraftEngine(DocumentEngine):
    """Declare the FigCraft routes; a page is a top-level frame, in canvas order."""

    PRODUCT = "figcraft"
    MIN_VERSION = "0.21.0"
    SOURCES = SOURCES
    CONVERSIONS = tuple((src, dst) for src in SOURCES for dst in SOURCES if src != dst)

    def top_frames(self, path: Path) -> list[dict[str, Any]]:
        """List the top-level frames of every canvas page."""
        info = json.loads(self.call(["info", path, "--json"]))
        return [frame for page in info["pages"] for frame in page["frames"]]

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        if path.suffix.lower()[1:] not in SOURCES:
            return super().inspect(path)
        return [(float(f["width"]), float(f["height"])) for f in self.top_frames(path)]

    def export_pdf(self, src: Path, dst: Path, report: Report) -> None:
        # `convert` draws only the current canvas page, and page names may repeat: export by id.
        frames = self.top_frames(src)
        if not frames:
            raise EngineFailed(f"{self.name}: {src} has no top-level frames")
        with TemporaryDirectory(dir=dst.parent) as directory:
            parts = []
            for number, frame in enumerate(frames):
                part = Path(directory) / f"{number}.pdf"
                self.call(["export", src, "--node", str(frame["id"]), "--out", part], report)
                parts.append(part)
            lib.run("combine", parts[0], dst, policy="editable", paths=parts)


engine = FigcraftEngine()
