# this_file: packages/mcruft/src/mcruft/__init__.py
"""Assemble, convert and export paged documents with explicit policies and loss reports."""

from pathlib import Path

from .engines.base import Capability, Engine, EngineInfo
from .engines.registry import engines
from .model import Asset, Document, Frame, Media, Page, merge
from .ops import convert
from .package import load, refresh, save
from .report import (
    EngineFailed,
    EngineUnavailable,
    Loss,
    McruftError,
    PackageError,
    Policy,
    Report,
    UnsupportedRoute,
    UnsupportedSchema,
)

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft")

__all__ = [
    "Asset",
    "Capability",
    "Document",
    "Engine",
    "EngineFailed",
    "EngineInfo",
    "EngineUnavailable",
    "Frame",
    "Loss",
    "McruftError",
    "Media",
    "PackageError",
    "Page",
    "Policy",
    "Report",
    "UnsupportedRoute",
    "UnsupportedSchema",
    "__version__",
    "convert",
    "convert_editable",
    "convert_fidelity",
    "engines",
    "load",
    "merge",
    "new",
    "open",
    "refresh",
    "save",
]


def new(title: str = "") -> Document:
    """Create an empty in-memory document."""
    doc = Document()
    doc.meta["title"] = title
    return doc


def open(path: Path | str) -> Document:
    """Load a `.mcruft` package folder, or wrap any supported file in a new document."""
    path = Path(path)
    if path.is_dir():
        return load(path)
    doc = new(path.stem)
    doc.add_file(path)
    return doc


def convert_editable(src: Path | str, dst: Path | str) -> Report:
    """Convert while keeping structure, even where appearance may shift."""
    return convert(src, dst, policy="editable")


def convert_fidelity(src: Path | str, dst: Path | str) -> Report:
    """Convert while keeping appearance, even where editability is lost."""
    return convert(src, dst, policy="fidelity")
