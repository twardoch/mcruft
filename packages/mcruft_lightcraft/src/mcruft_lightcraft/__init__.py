# this_file: packages/mcruft_lightcraft/src/mcruft_lightcraft/__init__.py
"""mcruft engine for LightCraft, driven through `lightcraft-cli`."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from mcruft.engines.document import DocumentEngine
from mcruft.report import EngineFailed, Loss, Report
from PIL import Image

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-lightcraft")


# PNG and JPEG stay with the core library and PhotoCraft, which need no photo development.
SOURCES = ("dng", "tif", "tiff", "webp", "avif")

NEW_SUBFILE_TYPE = 254  # TIFF tag


def image_count(path: Path) -> int:
    """Count the images in a multi-page TIFF or animation; raw files hold one photo."""
    if path.suffix.lower() == ".dng":
        return 1  # Its other images are thumbnails.
    count = 0
    try:
        with Image.open(path) as image:
            for index in range(getattr(image, "n_frames", 1)):
                image.seek(index)
                tags = getattr(image, "tag_v2", {})
                count += not tags.get(NEW_SUBFILE_TYPE, 0) & 1  # Bit 0 marks a thumbnail.
    except OSError:
        pass  # LightCraft reads variants that Pillow does not.
    return count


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
        for line in output.split("\n"):
            photo = json.loads(line or "{}").get("result") or {}
            if "width" in photo:
                return [(float(photo["width"]), float(photo["height"]))]
        raise EngineFailed(f"{self.name}: cannot read {path}")

    def export_pdf(self, src: Path, dst: Path, report: Report) -> None:
        # The CLI's own PDF export prints photos on Letter paper.
        with TemporaryDirectory(dir=dst.parent) as directory:
            developed = Path(directory) / "photo.jpg"
            self.call(["render", src, "-o", developed, "--quality", "95"], report)
            if (count := image_count(src)) > 1:
                report.losses.append(
                    Loss("unsupported", f"only the first of {count} images is used")
                )
            with Image.open(developed) as image:
                image.convert("RGB").save(dst, resolution=72, quality=95)


engine = LightcraftEngine()
