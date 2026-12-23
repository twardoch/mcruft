# this_file: packages/mcruft/src/mcruft/engines/base.py
"""The engine interface and the capabilities engines declare."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..model import Frame
from ..report import Policy, Report, UnsupportedRoute


def normalize_format(fmt: str) -> str:
    """Lower-case a file extension (without dot) and fold its aliases."""
    return {"jpeg": "jpg", "tif": "tiff"}.get(fmt.lower(), fmt.lower())


@dataclass(frozen=True)
class Capability:
    """One route an engine offers; `verified_with` names the backend it was tested against."""

    op: str
    src: str
    dst: str
    policy: Policy
    verified_with: str | None = None
    note: str = ""

    def matches(self, op: str, src: str, dst: str, policy: str) -> bool:
        """Compare a request with this route, treating format aliases as equal."""
        return (self.op, normalize_format(self.src), normalize_format(self.dst), self.policy) == (
            op,
            normalize_format(src),
            normalize_format(dst),
            policy,
        )


class Engine:
    """A backend. The defaults describe an engine that is absent and supports nothing."""

    name: str
    kind: Literal["cli", "mcp", "native", "lib"]

    def available(self) -> bool:
        """Tell whether the backend is installed and usable."""
        return False

    def version(self) -> str | None:
        """Return the backend version, or None when it is unknown."""
        return None

    def capabilities(self) -> list[Capability]:
        """List every route this engine declares."""
        return []

    def run(self, op: str, src: Path, dst: Path, *, policy: Policy, **opts: Any) -> Report:
        """Perform one declared operation; raise UnsupportedRoute for anything else."""
        raise UnsupportedRoute(f"{self.name}: {op} {policy}")

    def inspect(self, path: Path) -> list[tuple[float, float]]:
        """Return each page's (width, height) in points."""
        raise UnsupportedRoute(f"{self.name}: cannot inspect {path.suffix}")

    def probe(self, path: Path) -> tuple[Literal["video", "audio"], float]:
        """Return the kind and duration in seconds of a media file."""
        raise UnsupportedRoute(f"{self.name}: cannot probe {path.suffix}")

    def frames(self, path: Path, index: int) -> list[Frame]:
        """List the frames of one 0-based page."""
        raise UnsupportedRoute(f"{self.name}: cannot list frames of {path.suffix}")


@dataclass
class EngineInfo:
    """A snapshot of one discovered engine, as returned by `mcruft.engines()`."""

    name: str
    kind: str
    available: bool
    version: str | None
    capabilities: list[Capability]
