# this_file: packages/mcruft_deckcraft/src/mcruft_deckcraft/__init__.py
"""mcruft engine for DeckCraft, driven through `deckcraft-cli`."""

import json
import math
from pathlib import Path
from typing import Any, Literal

from mcruft.engines.base import Capability
from mcruft.engines.cli import CliEngine, page_indexes, pixel_scale
from mcruft.frames import rotated_bounds
from mcruft.model import Frame
from mcruft.report import Loss, Policy, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-deckcraft")


CONVERSIONS = [("pptx", "deckcraft"), ("deckcraft", "pptx"), ("pptx", "pdf"), ("pptx", "md")]


# DeckCraft shape kinds with one direct counterpart; the rest depend on whether they hold text.
KINDS: dict[str, Literal["image", "media", "group"]] = {
    "picture": "image",
    "video": "media",
    "audio": "media",
    "group": "group",
    "table": "group",
}


def read_shape(shape: dict[str, Any]) -> Frame:
    """Convert one shape of `slide.inspect` and its children."""
    x, y, width, height = shape["box"]
    rotation = float(shape.get("rotation", 0))
    text = shape.get("text")
    editable = shape["kind"] in ("textBox", "placeholder") or bool(text)
    return Frame(
        str(shape["id"]),
        KINDS.get(shape["kind"], "text" if editable else "vector"),
        rotated_bounds(x, y, width, height, rotation),
        rotation,
        text=text,
        children=[read_shape(child) for child in shape.get("children", [])],
    )


class DeckcraftEngine(CliEngine):
    """Declare and run the DeckCraft routes; page indexes are 0-based, as everywhere in mcruft."""

    PRODUCT = "deckcraft"
    MIN_VERSION = "0.10.0"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = [
            ("convert", src, dst, "editable") for src, dst in CONVERSIONS
        ]
        for src in ("pptx", "deckcraft"):
            routes += [
                ("export_pages", src, "pdf", "editable"),
                ("export_pages", src, "png", "fidelity"),
                ("frames", src, src, "editable"),
                ("set_text", src, src, "editable"),
                ("set_image", src, src, "editable"),
                ("place_media", src, src, "editable"),
            ]
        routes += [
            ("build_deck", "png", "pptx", "fidelity"),
            ("inspect", "deckcraft", "deckcraft", "editable"),
        ]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        if path.suffix.lower() != ".deckcraft":
            return super().inspect(path)
        info = json.loads(self.call(["info", path]))
        width, height = info["slideSize"]
        return [(float(width), float(height))] * len(info["slides"])

    def frames(self, path: Path, index: int) -> list[Frame]:
        command = "slide.inspect=" + json.dumps({"index": index})
        # --print shows each result as `<command> → <json>`.
        output = self.call(["run", "--in", Path(path), "--print", "--cmd", command])
        return [read_shape(shape) for shape in json.loads(output.partition("→")[2])["shapes"]]

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        args: list[str | Path]
        if op == "build_deck":
            images = [Path(p).absolute() for p in opts.get("images") or []]
            if not images:
                raise ValueError("build_deck requires at least one image")
            width, height = opts.get("size", (960, 540))
            if not all(math.isfinite(v) and v > 0 for v in (width, height)):
                raise ValueError("Slide dimensions must be finite and positive")
            args = ["run", "--cmd", "design.slideSize=" + json.dumps({"w": width, "h": height})]
            for image in images:
                args += [
                    "--cmd",
                    'slide.new={"layout":"blank"}',
                    "--cmd",
                    "insert.picture="
                    + json.dumps({"path": str(image), "rect": [0, 0, width, height]}),
                ]
            args += ["--cmd", 'slide.delete={"index":0}', "--save", dst]
            report.losses.append(Loss("raster", "slides are images"))
        elif op == "set_text":
            # Shape ids are unique only within a slide, so select the slide first.
            target = {"id": int(opts["frame"]), "text": opts["text"]}
            args = ["run", "--in", src, "--cmd", "slide.go=" + json.dumps({"index": opts["page"]})]
            args += ["--cmd", "text.set=" + json.dumps(target), "--save", dst]
            report.losses.append(Loss("effects", "new text takes the format of the old first run"))
        elif op == "set_image":
            picture = {"path": str(opts["image"]), "ids": [int(opts["frame"])]}
            args = ["run", "--in", src, "--cmd", "slide.go=" + json.dumps({"index": opts["page"]})]
            args += ["--cmd", "picture.change=" + json.dumps(picture), "--save", dst]
        elif op == "place_media":
            media = {"path": str(Path(opts["media"]).absolute()), "rect": list(opts["rect"])}
            args = ["run", "--in", src, "--cmd", "slide.go=" + json.dumps({"index": opts["page"]})]
            args += ["--cmd", f"insert.{opts['kind']}=" + json.dumps(media), "--save", dst]
        elif op == "export_pages":
            info = json.loads(self.call(["info", src]))
            pages = page_indexes(opts.get("pages"), len(info["slides"]))
            if dst.suffix.lower() == ".png":
                scale = pixel_scale(opts.get("dpi", 150))
                report.outputs = []
                for page in pages:
                    out = dst.with_name(f"{dst.stem}-{page:04d}.png")
                    self.call(
                        ["render", src, "--slide", str(page), "--scale", str(scale), out], report
                    )
                    report.outputs.append(out)
                report.losses.append(Loss("raster", "slides rasterised"))
                return report
            args = [
                "run",
                "--in",
                src,
                "--export",
                dst,
                "--export-params",
                json.dumps({"slides": pages}),
            ]
        else:
            args = ["convert", src, dst]
        if dst.suffix.lower() == ".pdf":
            report.losses.append(Loss("raster", "slide art rasterised"))
        self.call(args, report)
        return report


engine = DeckcraftEngine()
