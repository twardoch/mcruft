# this_file: packages/mcruft/src/mcruft/engines/lib.py
"""The always-available engine built on pypdf, python-pptx and Pillow."""

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Any
from zipfile import BadZipFile
from zlib import error as ZlibError

from PIL import Image
from pptx import Presentation
from pptx.exc import PythonPptxError
from pypdf import PdfReader, PdfWriter
from pypdf.errors import DependencyError, PyPdfError
from pypdf.generic import ArrayObject, DictionaryObject, NameObject

from ..report import EngineFailed, Loss, Policy, Report, UnsupportedRoute
from . import libs_pdfium, libs_psd, libs_resvg
from .base import Capability, Engine
from .cli import page_indexes, pixel_scale

# What the format libraries raise for damaged input. Lookup, type and value errors are included
# because the parsers hit them on files that are well-formed but incomplete. SyntaxError is the
# base of the XML errors.
PARSE_ERRORS = (
    PyPdfError,
    DependencyError,
    PythonPptxError,
    BadZipFile,
    ZlibError,
    Image.DecompressionBombError,
    AssertionError,
    AttributeError,
    LookupError,
    NotImplementedError,
    OSError,
    SyntaxError,
    TypeError,
    ValueError,
)


@contextmanager
def parsing(op: str, path: Path) -> Iterator[None]:
    """Turn a format library's own exceptions into EngineFailed, naming the file."""
    try:
        yield
    except PARSE_ERRORS as exc:
        if isinstance(exc, OSError) and exc.errno is not None:
            raise  # The file system failed, not the parser.
        raise EngineFailed(f"lib {op}: cannot read {path}: {exc}") from exc


def entry(owner: DictionaryObject, key: str) -> DictionaryObject:
    """Resolve a dictionary value, treating missing or malformed ones as empty."""
    value = owner.get(key)
    value = value.get_object() if value is not None else None
    return value if isinstance(value, DictionaryObject) else DictionaryObject()


def items(owner: DictionaryObject, key: str) -> list[Any]:
    """Resolve an array value, treating missing or malformed ones as empty."""
    value = owner.get(key)
    value = value.get_object() if value is not None else None
    return list(value) if isinstance(value, ArrayObject) else []


def keep_layers(reader: PdfReader, writer: PdfWriter) -> None:
    """Carry over layer visibility, which pypdf drops: hidden layers would become visible.

    Call it after adding the reader's pages, so that cloning finds the layers they refer to.
    """
    source = entry(reader.root_object, "/OCProperties")
    if not source:
        return
    added = source.clone(writer)
    merged = entry(writer.root_object, "/OCProperties")
    if not merged:
        writer.root_object[NameObject("/OCProperties")] = added
        return
    config, target = entry(added, "/D"), entry(merged, "/D")
    merged[NameObject("/D")] = target
    layers = items(added, "/OCGs")
    # List every layer explicitly, because the first file's base state applies to all of them.
    state = config.get("/BaseState")
    if state is not None and state.get_object() == "/OFF":
        hidden = [layer for layer in layers if layer not in items(config, "/ON")]
    else:
        hidden = [layer for layer in layers if layer in items(config, "/OFF")]
    visible = [layer for layer in layers if layer not in hidden]
    for owner, key, values in (
        (merged, "/OCGs", layers),
        (target, "/OFF", hidden),
        (target, "/ON", visible),
        (target, "/Order", items(config, "/Order")),
        (target, "/Locked", items(config, "/Locked")),
    ):
        owner[NameObject(key)] = ArrayObject([*items(owner, key), *values])


def has_layers(path: Path) -> bool:
    """Tell whether a PDF defines layers."""
    with parsing("inspect", path):
        return bool(entry(PdfReader(path).root_object, "/OCProperties"))


def has_text(path: Path) -> bool:
    """Tell whether a PDF or SVG still holds text that depends on fonts."""
    with parsing("inspect", path):
        if path.suffix.lower() == ".svg":
            return any(node.tag.rpartition("}")[2] == "text" for node in ET.parse(path).iter())
        return any(
            page.extract_text().strip()
            or any(
                note.get_object().get("/Subtype") in ("/Widget", "/FreeText")
                for note in items(page, "/Annots")
            )
            for page in PdfReader(path).pages
        )


def attachments(path: Path) -> list[str]:
    """Name the files embedded in a PDF, such as a native document kept for editing."""
    with parsing("inspect", path):
        return list(PdfReader(path).attachments)


def svg_size(path: Path) -> tuple[float, float]:
    """Read an SVG's size in points from absolute dimensions, else from its viewBox."""
    root = ET.parse(path).getroot()
    dimensions = [root.get(axis, "").strip() for axis in ("width", "height")]
    if "viewBox" in root.attrib and any(not value or value.endswith("%") for value in dimensions):
        values = [float(v) for v in re.split(r"[\s,]+", root.attrib["viewBox"].strip())]
        if len(values) != 4:
            raise UnsupportedRoute("SVG viewBox must have four numbers")
        size = [values[2] * 0.75, values[3] * 0.75]
    else:
        units = {"": 0.75, "px": 0.75, "pt": 1, "mm": 72 / 25.4, "cm": 72 / 2.54, "in": 72}
        size = []
        for axis in ("width", "height"):
            match = re.fullmatch(
                r"\s*(\d*\.?\d+(?:[eE][+-]?\d+)?)\s*(px|pt|mm|cm|in)?\s*", root.get(axis, "")
            )
            if match is None:
                raise UnsupportedRoute("SVG requires viewBox or absolute width/height")
            size.append(float(match[1]) * units[match[2] or ""])
    if not all(math.isfinite(v) and v > 0 for v in size):
        raise UnsupportedRoute("Page dimensions must be finite and positive")
    return size[0], size[1]


class LibEngine(Engine):
    """Pure-Python inspection, PDF page assembly and optional rasterizers."""

    name, kind = "lib", "lib"

    def available(self) -> bool:
        return True

    def version(self) -> str:
        return version("pypdf")

    def capabilities(self) -> list[Capability]:
        inspect = [
            Capability("inspect", fmt, fmt, policy, "lib " + library)
            for fmt, library in [
                ("pdf", "pypdf"),
                ("pptx", "python-pptx"),
                ("svg", "XML"),
                ("png", "Pillow"),
                ("jpg", "Pillow"),
                ("jpeg", "Pillow"),
            ]
            for policy in ("editable", "fidelity")
        ]
        raster = [
            Capability("export_pages", fmt, "png", "fidelity", "lib Pillow")
            for fmt in ("png", "jpg", "jpeg")
        ]
        return (
            inspect
            + raster
            + libs_pdfium.capabilities()
            + libs_resvg.capabilities()
            + libs_psd.capabilities()
            + [
                Capability(op, "pdf", "pdf", policy, "lib pypdf")
                for op in ("extract_pages", "combine")
                for policy in ("editable", "fidelity")
            ]
        )

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        with parsing("inspect", path):
            return self.page_sizes(path)

    def page_sizes(self, path: Path) -> list[tuple[float, float]]:
        """Read page sizes; `inspect` translates the libraries' errors."""
        match path.suffix.lower():
            case ".pdf":
                sizes = []
                for page in PdfReader(path).pages:
                    size = float(page.mediabox.width), float(page.mediabox.height)
                    sizes.append(size[::-1] if page.rotation % 180 else size)
                return sizes
            case ".pptx":
                prs = Presentation(str(path))
                # python-pptx reports EMU (12,700 per point); None means the size is undeclared.
                if prs.slide_width is None or prs.slide_height is None:
                    raise UnsupportedRoute("Presentation does not declare a slide size")
                return [(prs.slide_width / 12700, prs.slide_height / 12700)] * len(prs.slides)
            case ".svg":
                return [svg_size(path)]
            case ".psd" if libs_psd.capabilities():
                return libs_psd.inspect(path)
            case ".png" | ".jpg" | ".jpeg":
                with Image.open(path) as image:
                    dpi = image.info.get("dpi", (72, 72))
                    if any(d <= 0 for d in dpi):
                        raise UnsupportedRoute("Image DPI must be positive")
                    return [(image.width * 72 / dpi[0], image.height * 72 / dpi[1])]
            case _:
                return super().inspect(path)

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        if op == "inspect" or not any(
            c.matches(op, src.suffix[1:], dst.suffix[1:], policy) for c in self.capabilities()
        ):
            raise UnsupportedRoute(f"lib: {op} ({policy})")
        if src.suffix.lower() == ".svg":
            return libs_resvg.render(op, src, dst, policy, **opts)
        if op == "export_pages" and src.suffix.lower() == ".pdf":
            return libs_pdfium.export_pages(src, dst, policy, **opts)
        if op == "export_pages":
            return self.render_image(src, dst, policy, **opts)
        writer = PdfWriter()
        try:
            if op == "extract_pages":
                with parsing(op, src):
                    reader = PdfReader(src)
                    count = len(reader.pages)
                indexes = opts["pages"]
                if any(i < 0 or i >= count for i in indexes):
                    raise IndexError("PDF page index out of range")
                with parsing(op, src):
                    for index in indexes:
                        writer.add_page(reader.pages[index])
                    keep_layers(reader, writer)
            else:
                for path in opts.get("paths", [src]):
                    with parsing(op, path):
                        reader = PdfReader(path)
                        writer.append(reader)
                        keep_layers(reader, writer)
            with parsing(op, src):
                writer.write(dst)
        except OSError as exc:
            raise EngineFailed(f"lib {op}: {exc}") from exc
        finally:
            writer.close()
        return Report(op, policy, self.name, self.version(), [dst])

    def render_image(self, src: Path, dst: Path, policy: Policy, **opts: Any) -> Report:
        """Resample a raster image to the requested DPI as numbered PNG files."""
        pages = page_indexes(opts.get("pages"), 1)
        dpi = opts.get("dpi", 150)
        scale = pixel_scale(dpi)
        width, height = (max(1, round(v * scale)) for v in self.inspect(src)[0])
        outputs = []
        losses = []
        try:
            with Image.open(src) as image:
                if image.info.get("icc_profile"):
                    losses.append(Loss("effects", "ICC profile not kept"))
                rendered = image.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
                for page in pages:
                    out = dst.with_name(f"{dst.stem}-{page:04d}.png")
                    rendered.save(out, dpi=(dpi, dpi), icc_profile=None)
                    outputs.append(out)
        except OSError as exc:
            raise EngineFailed(f"lib export_pages: {exc}") from exc
        return Report("export_pages", policy, self.name, self.version(), outputs, losses)


engine = LibEngine()
