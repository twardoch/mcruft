# this_file: packages/mcruft_lightcraft/src/mcruft_lightcraft/__init__.py
"""mcruft engine for LightCraft, driven through `lightcraft-cli`."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from mcruft.engines.document import DocumentEngine
from mcruft.report import EngineFailed, Report
from PIL import Image

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-lightcraft")


# PNG and JPEG stay with the core library and PhotoCraft, which need no photo development.
SOURCES = ("dng", "tif", "tiff", "webp", "avif")


class LightcraftEngine(DocumentEngine):
    """Declare the LightCraft routes; a photo is one page at 72 dpi (1 px = 1 pt)."""

    PRODUCT = "lightcraft"
    MIN_VERSION = "0.23.0"
    SOURCES = SOURCES
    PDF_POLICY = "fidelity"

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        if path.suffix.lower()[1:] not in SOURCES:
            return super().inspect(path)
        # A failed import still answers, but without a result.
        output = self.call(["run", "--import", path.absolute(), "photo.inspect"])
        for line in output.splitlines():
            photo = json.loads(line).get("result") or {}
            if "width" in photo:
                return [(float(photo["width"]), float(photo["height"]))]
        raise EngineFailed(f"{self.name}: cannot read {path}")

    def export_pdf(self, src: Path, dst: Path, report: Report) -> None:
        # The CLI's own PDF export prints photos on Letter paper.
        with TemporaryDirectory(dir=dst.parent) as directory:
            developed = Path(directory) / "photo.jpg"
            self.call(["render", src, "-o", developed, "--quality", "95"], report)
            with Image.open(developed) as image:
                image.convert("RGB").save(dst, resolution=72, quality=95)


engine = LightcraftEngine()
