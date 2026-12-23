# this_file: packages/mcruft_soundcraft/src/mcruft_soundcraft/__init__.py
"""mcruft engine for SoundCraft, driven through `soundcraft-cli`."""

import json
from pathlib import Path
from typing import Any, Literal

from mcruft.engines.base import Capability
from mcruft.engines.cli import CliEngine
from mcruft.report import Policy, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-soundcraft")


READABLE = ("wav", "aiff", "flac", "mp3", "m4a", "ogg")
WRITABLE = ("wav", "aiff", "flac")


class SoundcraftEngine(CliEngine):
    """Declare and run the SoundCraft routes."""

    PRODUCT = "soundcraft"
    MIN_VERSION = "0.21.0"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = [
            ("probe", fmt, fmt, "editable") for fmt in READABLE
        ]
        routes += [
            ("convert", src, dst, "fidelity") for src in READABLE for dst in WRITABLE if src != dst
        ]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def probe(self, path: Path) -> tuple[Literal["video", "audio"], float]:
        return "audio", float(json.loads(self.call(["info", Path(path)]))["seconds"])

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        self.call(["convert", src, dst], report)
        return report


engine = SoundcraftEngine()
