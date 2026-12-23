# this_file: packages/mcruft_vectorcraft/src/mcruft_vectorcraft/__init__.py
"""mcruft engine for VectorCraft, driven through `vectorcraft-cli`."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from mcruft.engines.base import Capability
from mcruft.engines.cli import CliEngine, page_indexes, pixel_scale
from mcruft.engines.lib import attachments, has_layers, has_text, keep_layers
from mcruft.report import EngineFailed, Loss, Policy, Report
from pypdf import PdfReader, PdfWriter

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-vectorcraft")


CONVERSIONS: list[tuple[str, str, Policy]] = [
    ("svg", "pdf", "editable"),
    ("svg", "png", "fidelity"),
    ("svg", "ai", "editable"),
    ("svg", "vectorcraft", "editable"),
    ("pdf", "svg", "editable"),
    ("pdf", "psd", "fidelity"),
    ("vectorcraft", "pdf", "editable"),
    ("vectorcraft", "svg", "editable"),
    ("vectorcraft", "png", "fidelity"),
]


# How the CLI's error ends when it can select nothing, or no text. It cannot select text on hidden
# layers either, so the result is checked for live text.
NO_TEXT = ("nothing selected", "Create Outlines: select text objects")


def report_live_text(path: Path, report: Report) -> None:
    """Record a loss when an outline pass left text that still depends on fonts."""
    if has_text(path):
        report.losses.append(
            Loss("fonts", "text in hidden layers, forms or annotations was not outlined")
        )


class VectorcraftEngine(CliEngine):
    """Declare and run the VectorCraft routes; page indexes are 0-based, as everywhere in mcruft."""

    PRODUCT = "vectorcraft"
    MIN_VERSION = "0.16.0"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = [("convert", *row) for row in CONVERSIONS]
        routes += [
            ("outline_text", src, dst, "fidelity")
            for src in ("pdf", "svg", "vectorcraft", "ai")
            for dst in ("pdf", "svg")
        ]
        routes += [("export_pages", src, "pdf", "editable") for src in ("vectorcraft", "svg", "ai")]
        routes += [("export_pages", src, "png", "fidelity") for src in ("vectorcraft", "svg", "ai")]
        routes += [("inspect", ext, ext, "editable") for ext in ("vectorcraft", "ai", "eps")]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        if path.suffix.lower() not in (".vectorcraft", ".ai", ".eps"):
            return super().inspect(path)
        info = json.loads(self.call(["info", path]))
        # VectorCraft info uses [x, y, width, height], unlike DesignCraft bounds.
        return [(float(a["rect"][2]), float(a["rect"][3])) for a in info["artboards"]]

    def pdf_options(self, dst: Path, policy: Policy) -> list[str]:
        """Keep the native document inside editable PDFs.

        CLI 0.16 embeds it by default and rejects the flag; later CLIs embed it only on request,
        except in `run --export`, which always does. Partial page selections cannot carry it, and the CLI then says so in its warnings.
        """
        flag = "--preserve-editing"
        if (
            dst.suffix.lower() != ".pdf"
            or policy != "editable"
            or flag not in self.call(["--help"])
        ):
            return []
        return [flag]

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        options = self.pdf_options(dst, policy)
        args: list[str | Path] = ["convert", src, dst]
        if op == "outline_text":
            outline = [
                "--cmd",
                "layer.unlockAll",
                "--cmd",
                "select.all",
                "--cmd",
                "type.createOutlines",
            ]
            try:
                self.call(["run", "--in", src, *outline, "--export", dst], report)
            except EngineFailed as exc:
                if not str(exc).rstrip().endswith(NO_TEXT):
                    raise
                report.warnings.append("no selectable text to outline")
                if src.suffix.lower() == dst.suffix.lower():
                    shutil.copyfile(src, dst)
                    report_live_text(dst, report)
                    return report
                self.call(["run", "--in", src, "--export", dst], report)
            report_live_text(dst, report)
            if src.suffix.lower() == ".pdf" and has_layers(src):
                report.losses.append(Loss("unsupported", "layers flattened, hidden ones dropped"))
            if dst.suffix.lower() == ".pdf" and attachments(dst):
                report.warnings.append("the outlined PDF embeds an editable VectorCraft copy")
            report.losses.append(
                Loss(
                    "layout",
                    "re-imported via VectorCraft: links, annotations and forms may be dropped",
                )
            )
            return report
        if op == "export_pages":
            count = len(json.loads(self.call(["info", src]))["artboards"])
            pages = page_indexes(opts.get("pages"), count)
            if dst.suffix.lower() == ".png":
                report.outputs = []
                for page in pages:
                    out = dst.with_name(f"{dst.stem}-{page:04d}.png")
                    self.call(
                        [
                            "convert",
                            src,
                            out,
                            "--artboard",
                            str(page),
                            "--scale",
                            str(pixel_scale(opts.get("dpi", 150))),
                        ],
                        report,
                    )
                    report.outputs.append(out)
                report.losses.append(Loss("raster", "vector artwork rasterised"))
                return report
            if len(set(pages)) != len(pages):
                # --range drops duplicates; join single-artboard exports to retain them.
                with TemporaryDirectory(dir=dst.parent) as directory, PdfWriter() as writer:
                    for index, page in enumerate(pages):
                        part = Path(directory) / f"{index}.pdf"
                        self.call(["convert", src, part, "--artboard", str(page)], report)
                        reader = PdfReader(part)
                        writer.append(reader)
                        keep_layers(reader, writer)
                    writer.write(dst)
                report.warnings.append("repeated pages: native document not embedded")
                return report
            args += (
                ["--artboard", str(pages[0])]
                if len(pages) == 1
                else ["--range", ",".join(str(i + 1) for i in pages)]
            )
        elif dst.suffix.lower() == ".png":
            args += ["--scale", str(pixel_scale(opts.get("dpi", 150)))]
        if dst.suffix.lower() in (".png", ".psd"):
            report.losses.append(Loss("raster", "vector artwork rasterised"))
        self.call([*args, *options], report)
        return report


engine = VectorcraftEngine()
