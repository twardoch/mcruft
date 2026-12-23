# this_file: packages/mcruft_effectcraft/src/mcruft_effectcraft/__init__.py
"""mcruft engine for EffectCraft, driven through `effectcraft-cli`."""

import json
from pathlib import Path
from typing import Any, Literal

from mcruft.engines.base import Capability
from mcruft.engines.cli import CliEngine
from mcruft.report import EngineFailed, Policy, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-effectcraft")


class EffectcraftEngine(CliEngine):
    """Declare and run the EffectCraft routes for a project's active composition."""

    PRODUCT = "effectcraft"
    MIN_VERSION = "0.26.0"

    def capabilities(self) -> list[Capability]:
        routes: list[tuple[str, str, str, Policy]] = [
            ("probe", "ecproj", "ecproj", "editable"),
            ("export_stills", "ecproj", "png", "fidelity"),
            ("convert", "ecproj", "mp4", "fidelity"),
        ]
        return [Capability(*row, f"{self.PRODUCT}-cli {self.MIN_VERSION}") for row in routes]

    def probe(self, path: Path) -> tuple[Literal["video", "audio"], float]:
        info = json.loads(self.call(["--project", Path(path), "info", "--json"]))
        if not info.get("activeComp"):
            raise EngineFailed(f"{self.name}: {path} has no active composition")
        return "video", float(info["activeComp"]["duration"])

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        src, dst = Path(src), Path(dst)
        self.check_route(op, src, dst, policy)
        report = self.report(op, policy, [dst])
        if op == "convert":
            self.call(["--project", src, "render", "--out", dst], report)
            return report
        report.outputs = []
        for number, time in enumerate(opts["times"]):
            output = dst.with_name(f"{dst.stem}-{number:04d}.png")
            self.call(
                ["--project", src, "render-frame", "--time", str(time), "--out", output], report
            )
            report.outputs.append(output)
        return report


engine = EffectcraftEngine()
