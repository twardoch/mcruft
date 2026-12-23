# this_file: packages/mcruft_filmcraft/src/mcruft_filmcraft/__init__.py
"""mcruft engine for FilmCraft, driven through `filmcraft-cli`."""

import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from mcruft.engines.base import Capability
from mcruft.engines.cli import CliEngine
from mcruft.report import EngineFailed, Policy, Report, UnsupportedRoute

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-filmcraft")


# FilmCraft measures time in ticks.
TICKS_PER_SECOND = 254_016_000_000
VIDEO = ("mp4", "mov", "m4v", "webm", "mkv", "avi")
AUDIO = ("wav", "mp3", "m4a", "flac", "aiff", "ogg")
KINDS: dict[str, Literal["video", "audio"]] = {"Movie": "video", "AudioOnly": "audio"}


class FilmcraftEngine(CliEngine):
    """Declare and run the FilmCraft routes for time-based media."""

    PRODUCT = "filmcraft"
    MIN_VERSION = "0.21.1"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = [
            ("probe", fmt, fmt, "editable") for fmt in (*VIDEO, *AUDIO)
        ]
        routes += [("export_stills", fmt, "png", "fidelity") for fmt in VIDEO]
        routes += [("build_video", "png", "mp4", "fidelity")]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def probe(self, path: Path) -> tuple[Literal["video", "audio"], float]:
        path = Path(path).absolute()
        # FilmCraft exits with 0 for unreadable files and leaves `info` empty.
        info = json.loads(self.call(["exec", "mediaBrowser.probe", f"path={path}"]))["info"]
        if not info:
            raise EngineFailed(f"{self.name}: cannot read {path}")
        if info["kind"] not in KINDS:
            raise UnsupportedRoute(f"{self.name}: {path} is neither video nor audio")
        return KINDS[info["kind"]], info["duration"] / TICKS_PER_SECOND

    def script(self, folder: Path, steps: list[tuple[str, dict[str, Any]]], report: Report) -> None:
        """Run commands in one session; FilmCraft keeps no state between runs."""
        path = folder / "script.jsonl"
        lines = [json.dumps({"id": name, "params": params}) for name, params in steps]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.call(["run", path], report)

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src).absolute(), Path(dst).absolute()
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        steps: list[tuple[str, dict[str, Any]]]
        if op == "export_stills":
            report.outputs = [
                dst.with_name(f"{dst.stem}-{n:04d}.png") for n in range(len(opts["times"]))
            ]
            steps = [
                ("file.import", {"paths": [str(src)]}),
                ("file.newSequenceFromClip", {"items": [1]}),
            ]
            for time, output in zip(opts["times"], report.outputs, strict=True):
                # `time` must be in ticks: the command ignores a `seconds` parameter.
                still = {"path": str(output), "format": "png", "target": "program"}
                steps.append(
                    ("file.exportFrame", still | {"time": math.floor(time * TICKS_PER_SECOND)})
                )
        else:
            width, height = opts["size"]
            sequence = {"name": "pages", "width": width, "height": height, "fps": opts["fps"]}
            steps = [
                ("file.import", {"paths": [str(Path(p).absolute()) for p in opts["images"]]}),
                ("file.newSequence", sequence),
            ]
            start = 0.0
            for item, seconds in enumerate(opts["durations"], 1):
                place = {"item": item, "track": "V1", "seconds": start}
                steps.append(("timeline.place", place | {"duration": {"seconds": seconds}}))
                start += seconds
            steps.append(("file.exportMedia", {"path": str(dst), "format": "h264"}))
        with TemporaryDirectory(dir=dst.parent) as directory:
            self.script(Path(directory), steps, report)
        missing = [path.name for path in report.outputs if not path.is_file()]
        if missing:
            raise EngineFailed(f"{self.name} {op}: no output for {', '.join(missing)}")
        return report


engine = FilmcraftEngine()
