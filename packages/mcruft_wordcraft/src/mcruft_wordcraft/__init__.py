# this_file: packages/mcruft_wordcraft/src/mcruft_wordcraft/__init__.py
"""mcruft engine for WordCraft, driven through `wordcraft-cli`."""

from pathlib import Path

from mcruft.engines.document import DocumentEngine
from mcruft.report import Loss, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-wordcraft")


SOURCES = ("docx", "odt", "rtf")


class WordcraftEngine(DocumentEngine):
    """Declare the WordCraft routes."""

    PRODUCT = "wordcraft"
    MIN_VERSION = "0.21.0"
    SOURCES = SOURCES
    CONVERSIONS = tuple(
        (src, dst) for src in SOURCES for dst in (*SOURCES, "html", "md", "txt") if src != dst
    )

    def convert(self, src: Path, dst: Path, report: Report) -> None:
        super().convert(src, dst, report)
        if dst.suffix.lower() in (".md", ".txt"):
            report.losses.append(Loss("layout", "page layout and most formatting are not kept"))


engine = WordcraftEngine()
