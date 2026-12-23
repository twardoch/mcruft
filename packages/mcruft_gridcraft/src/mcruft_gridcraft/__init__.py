# this_file: packages/mcruft_gridcraft/src/mcruft_gridcraft/__init__.py
"""mcruft engine for GridCraft, driven through `gridcraft-cli`."""

import json
from pathlib import Path
from zipfile import is_zipfile

from mcruft.engines.document import DocumentEngine
from mcruft.report import EngineFailed, Loss, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-gridcraft")


class GridcraftEngine(DocumentEngine):
    """Declare the GridCraft routes; a page is a printed page, over all visible sheets."""

    PRODUCT = "gridcraft"
    MIN_VERSION = "0.20.0"
    SOURCES = ("xlsx",)
    CONVERSIONS = (("xlsx", "csv"),)

    def check(self, src: Path) -> None:
        """Refuse damaged workbooks, which GridCraft opens as if they were empty or text."""
        if not is_zipfile(src):
            raise EngineFailed(f"{self.name}: {src} is not an XLSX workbook")

    def export_pdf(self, src: Path, dst: Path, report: Report) -> None:
        self.check(src)
        # `convert` prints only the active sheet.
        target = json.dumps({"path": str(dst.absolute()), "sheets": "all"})
        self.call(["run", "--in", src, "--cmd", f"file.exportPdf={target}"], report)

    def convert(self, src: Path, dst: Path, report: Report) -> None:
        self.check(src)
        super().convert(src, dst, report)
        report.losses.append(Loss("unsupported", "only values of the active sheet are exported"))


engine = GridcraftEngine()
