# this_file: packages/mcruft_designcraft/src/mcruft_designcraft/__init__.py
"""mcruft engine for DesignCraft, driven through `designcraft-cli`."""

import base64
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal
from zipfile import ZipFile, is_zipfile

from mcruft.engines.base import Capability
from mcruft.engines.cli import CliEngine, page_indexes, pixel_scale
from mcruft.engines.lib import keep_layers
from mcruft.model import Frame
from mcruft.report import EngineFailed, Loss, Policy, Report, UnsupportedRoute
from pypdf import PdfReader, PdfWriter

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-designcraft")


# Formats DesignCraft can both open and inspect.
FORMATS = ("idml", "designcraft")


KINDS: dict[str, Literal["text", "image", "group"]] = {
    "<text frame>": "text",
    "<image>": "image",
    "<group>": "group",
}


# DesignCraft marks embedded objects in story text with these characters. Others from the same
# private range (page numbers, indents, icon glyphs) are plain text that a new text can repeat.
EMBEDDED = {
    "\ue009": "a table",
    "\ue00a": "a footnote",
    "\ue00b": "a cross-reference target",
    "\ue00c": "a cross-reference",
    "\ue00d": "an index entry",
    "\ue00e": "an anchored object",
    "\ue00f": "an endnote",
    "\ue010": "a note",
}


def has_notes(path: Path) -> bool:
    """Look for editorial notes in IDML stories; DesignCraft drops them when it opens the file."""
    if not is_zipfile(path):
        return False
    with ZipFile(path) as package:
        stories = [name for name in package.namelist() if name.startswith("Stories/")]
        return any(re.search(rb"<Note[\s>]", package.read(name)) for name in stories)


def flatten(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """List page items depth first, including the children of groups."""
    return [found for item in items for found in (item, *flatten(item.get("children", [])))]


class DesigncraftEngine(CliEngine):
    """Declare and run the DesignCraft routes; page indexes are 0-based, as everywhere in mcruft."""

    PRODUCT = "designcraft"
    MIN_VERSION = "0.12.0"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = [
            ("convert", src, dst, "editable")
            for src in FORMATS
            for dst in ("pdf", "pptx", "idml", "designcraft")
        ]
        for src in FORMATS:
            routes += [
                ("export_pages", src, "pdf", "editable"),
                ("export_pages", src, "png", "fidelity"),
                ("frames", src, src, "editable"),
                ("set_text", src, src, "editable"),
                ("set_image", src, src, "editable"),
            ]
        routes += [("inspect", ext, ext, "editable") for ext in FORMATS]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        path = Path(path)
        if path.suffix.lower()[1:] not in FORMATS:
            return super().inspect(path)
        info = json.loads(self.call(["run", "--in", path, "--cmd", "document.inspect"]))
        pages = sorted(
            (p for spread in info["spreads"] for p in spread["pages"]),
            key=lambda page: page["index"],
        )
        return [(p["bounds"][2] - p["bounds"][0], p["bounds"][3] - p["bounds"][1]) for p in pages]

    def frames(self, path: Path, index: int) -> list[Frame]:
        """List items whose centre lies on the page; pasteboard items belong to no page."""
        path = Path(path)
        info = json.loads(self.call(["run", "--in", path, "--cmd", "document.inspect"]))
        page_indexes([index], info["pageCount"])
        spread, page = next(
            (spread, page)
            for spread in info["spreads"]
            for page in spread["pages"]
            if page["index"] == index
        )
        left, top, right, bottom = page["bounds"]
        items = [
            item
            for item in spread["items"]
            if left <= (item["bounds"][0] + item["bounds"][2]) / 2 < right
            and top <= (item["bounds"][1] + item["bounds"][3]) / 2 < bottom
        ]
        # Rotation and full text need one query per item; send them all in a single run.
        commands: list[str | Path] = []
        for item in flatten(items):
            commands += ["--cmd", "transform.info=" + json.dumps({"ids": [item["id"]]})]
            if item.get("story") is not None:
                commands += ["--cmd", "story.get=" + json.dumps({"story": item["story"]})]
        output = self.call(["run", "--in", path, *commands]) if commands else ""
        answers = iter([json.loads(line) for line in output.split("\n") if line.strip()])
        # str.splitlines would also split at the soft returns inside the JSON strings.

        def read_item(item: dict[str, Any]) -> Frame:
            x0, y0, x1, y1 = item["bounds"]
            rotation = -next(answers)["rotation"] or 0.0  # DesignCraft counts counter-clockwise.
            text = next(answers)["text"] if item.get("story") is not None else None
            return Frame(
                str(item["id"]),
                KINDS.get(item["kind"], "vector"),
                (x0 - left, y0 - top, x1 - x0, y1 - y0),
                rotation,
                text=text,
                children=[read_item(child) for child in item.get("children", [])],
            )

        return [read_item(item) for item in items]

    def set_text(self, src: Path, dst: Path, frame: str, text: str, report: Report) -> None:
        """Replace the story shown in a frame and save in the source's format."""
        info = json.loads(self.call(["run", "--in", src, "--cmd", "document.inspect"]))
        items = flatten([item for spread in info["spreads"] for item in spread["items"]])
        story = next((item.get("story") for item in items if str(item["id"]) == frame), None)
        if story is None:
            raise EngineFailed(f"{self.name}: no text frame {frame} in {src}")
        query = "story.get=" + json.dumps({"story": story})
        current = json.loads(self.call(["run", "--in", src, "--cmd", query]))["text"]
        if held := [name for character, name in EMBEDDED.items() if character in current]:
            raise UnsupportedRoute(
                f"{self.name}: the text of frame {frame} holds {', '.join(held)}, "
                "which replacing it would delete"
            )
        report.losses.append(Loss("effects", "new text takes the format of the old first run"))
        if sum(item.get("story") == story for item in items) > 1:
            report.losses.append(Loss("layout", "the text of all linked frames was replaced"))
        self.edit(src, dst, "story.setText", {"story": story, "text": text}, report)

    def edit(
        self, src: Path, dst: Path, command: str, params: dict[str, Any], report: Report
    ) -> None:
        """Run one editing command and save in the source's format."""
        if src.suffix.lower() == ".idml" and has_notes(src):
            report.losses.append(Loss("unsupported", "the document's editorial notes are dropped"))
        save = "file.exportIdml" if dst.suffix.lower() == ".idml" else "file.save"
        steps = [(command, params), (save, {"path": str(dst.absolute())})]
        # Images and long texts do not fit on a command line.
        script = dst.with_name(f"{dst.stem}.script")
        lines = []
        for name, values in steps:
            # `$` starts a reference to an earlier result; `$$` is the character itself.
            literal = {
                key: value.replace("$", "$$") if isinstance(value, str) else value
                for key, value in values.items()
            }
            lines.append(json.dumps({"command": name, "params": literal}))
        try:
            script.write_text("\n".join(lines))
            self.call(["script", script, "--in", src], report)
        finally:
            script.unlink(missing_ok=True)

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        if op == "set_text":
            self.set_text(src, dst, opts["frame"], opts["text"], report)
            return report
        if op == "set_image":
            # Sent as data, the image is embedded; the page's asset must work without its file.
            path = Path(opts["image"])
            data = base64.b64encode(path.read_bytes()).decode()
            image = {"base64": data, "name": path.name, "frame": int(opts["frame"])}
            self.edit(src, dst, "file.place", image, report)
            return report
        args: list[str | Path] = ["run", "--in", src]
        if op == "export_pages":
            pages = page_indexes(opts.get("pages"), len(self.inspect(src)))
            if dst.suffix.lower() == ".png":
                scale = pixel_scale(opts.get("dpi", 150))
                # PNG export always includes bleed; remove it in this unsaved session.
                args += ["--cmd", 'layout.documentSetup={"bleed":0}']
                report.outputs = []
                for page in pages:
                    out = dst.with_name(f"{dst.stem}-{page:04d}.png")
                    # --page is 0-based: sample exports match --all-pages page-(N+1).
                    self.call(
                        [*args, "--page", str(page), "--scale", str(scale), "--export", out], report
                    )
                    report.outputs.append(out)
                report.losses.append(Loss("raster", "pages rasterised"))
                return report
            # PDF options take 1-based positions and keep their order, but newer CLIs drop
            # duplicates: export each page once, then repeat pages from that file.
            unique = list(dict.fromkeys(pages))
            args += ["--pdf-options", json.dumps({"pages": [i + 1 for i in unique]})]
            if len(unique) != len(pages):
                with TemporaryDirectory(dir=dst.parent) as directory, PdfWriter() as writer:
                    once = Path(directory) / "unique.pdf"
                    self.call([*args, "--export", once], report)
                    reader = PdfReader(once)
                    writer.append(reader, pages=[unique.index(page) for page in pages])
                    keep_layers(reader, writer)
                    writer.write(dst)
                return report
        self.call([*args, "--export", dst], report)
        return report


engine = DesigncraftEngine()
