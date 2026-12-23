# this_file: packages/mcruft/src/mcruft/engines/document.py
"""Shared base for products whose pages exist only once the document is laid out as PDF."""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ..report import Policy, Report
from . import libs_pdfium
from .base import Capability
from .cli import CliEngine, page_indexes
from .lib import engine as lib


class DocumentEngine(CliEngine):
    """Export a whole document to PDF, then take pages from it.

    The CLIs select pages in different ways and several drop order or duplicates. Selecting from
    the full PDF gives every product the guarantees of SPEC §5.2.
    """

    # Formats with pages, and further (source, target) pairs for `<cli> convert`.
    SOURCES: tuple[str, ...]
    CONVERSIONS: tuple[tuple[str, str], ...] = ()
    # Whether PDF output keeps structure; photos have none to keep.
    PDF_POLICY: Policy = "editable"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = []
        for src in self.SOURCES:
            routes += [
                ("inspect", src, src, "editable"),
                ("convert", src, "pdf", self.PDF_POLICY),
                ("export_pages", src, "pdf", self.PDF_POLICY),
            ]
            if libs_pdfium.capabilities():
                routes.append(("export_pages", src, "png", "fidelity"))
        routes += [("convert", src, dst, "editable") for src, dst in self.CONVERSIONS]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def export_pdf(self, src: Path, dst: Path, report: Report) -> None:
        """Write every page to one PDF; override where `convert` covers only a part."""
        self.call(["convert", src, dst], report)

    def convert(self, src: Path, dst: Path, report: Report) -> None:
        """Convert a whole file to a format other than PDF."""
        self.call(["convert", src, dst], report)

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        if path.suffix.lower()[1:] not in self.SOURCES:
            return super().inspect(path)
        with TemporaryDirectory(prefix="mcruft-inspect-") as directory:
            whole = Path(directory) / "whole.pdf"
            self.export_pdf(path, whole, Report("inspect"))
            return lib.inspect(whole)

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        if op == "convert":
            (self.export_pdf if dst.suffix.lower() == ".pdf" else self.convert)(src, dst, report)
            return report
        with TemporaryDirectory(dir=dst.parent) as directory:
            whole = Path(directory) / "whole.pdf"
            self.export_pdf(src, whole, report)
            pages = page_indexes(opts.get("pages"), len(lib.inspect(whole)))
            if dst.suffix.lower() == ".pdf":
                lib.run("extract_pages", whole, dst, policy="editable", pages=pages)
                return report
            rendered = libs_pdfium.export_pages(
                whole, dst, policy, pages=pages, dpi=opts.get("dpi", 150)
            )
            report.outputs = rendered.outputs
            report.losses += rendered.losses
        return report
