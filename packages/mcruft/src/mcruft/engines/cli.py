# this_file: packages/mcruft/src/mcruft/engines/cli.py
"""Shared plumbing for engines driven through an ArtCraft command-line binary."""

import importlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..mcp import McpSession
from ..report import EngineFailed, EngineUnavailable, Policy, Report, UnsupportedRoute
from .base import Engine


def run_cli(argv: Sequence[str | Path], timeout: float = 600) -> subprocess.CompletedProcess[str]:
    """Run a CLI with absolute paths; failures carry the argv and the end of its messages."""
    args = [str(arg.absolute()) if isinstance(arg, Path) else arg for arg in argv]
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        # Some CLIs explain failures on stdout.
        tail = getattr(exc, "stderr", "") or getattr(exc, "stdout", "") or str(exc)
        if isinstance(tail, bytes):
            tail = tail.decode(errors="replace")
        raise EngineFailed(f"{shlex.join(args)}\n{tail[-4000:]}") from exc


def parse_version(text: str) -> str:
    """Extract the first MAJOR.MINOR.PATCH version from CLI output."""
    match = re.search(r"\b\d+\.\d+\.\d+(?:[a-zA-Z0-9.+-]*)?", text)
    if match is None:
        raise EngineFailed(f"No version number in CLI output: {text[:200]}")
    return match[0]


def release_tuple(version: str) -> tuple[int, ...]:
    """Return the numeric MAJOR.MINOR.PATCH of a parsed version, ignoring any suffix."""
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def page_indexes(pages: list[int] | None, count: int) -> list[int]:
    """Validate a 0-based page selection, keeping order and duplicates; None selects all."""
    indexes = list(range(count)) if pages is None else list(pages)
    if not indexes:
        raise ValueError("Select at least one page")
    if any(type(i) is not int or i < 0 or i >= count for i in indexes):
        raise IndexError(f"Page indexes must be integers in 0..{count - 1}")
    return indexes


def pixel_scale(dpi: float) -> float:
    """Convert DPI to pixels per point, rejecting unusable values."""
    if not math.isfinite(dpi) or dpi <= 0:
        raise ValueError("DPI must be finite and positive")
    return dpi / 72


def json_values(output: str) -> list[Any]:
    """Parse output that is one JSON document or has one per line, skipping other lines."""
    values = []
    for part in (output, *output.split("\n")):  # JSON may hold other line separators
        try:
            values.append(json.loads(part))
        except json.JSONDecodeError:
            continue  # Some CLIs print human-readable progress instead of JSON.
        if part is output:
            break
    return values


def json_warnings(value: Any) -> list[str]:
    """Collect warning lists nested anywhere in a CLI's JSON result."""
    if isinstance(value, list):
        return [warning for item in value for warning in json_warnings(item)]
    if not isinstance(value, dict):
        return []
    return [
        warning
        for key, item in value.items()
        for warning in (
            item
            if key in ("warnings", "importWarnings") and isinstance(item, list)
            else json_warnings(item)
        )
    ]


class CliEngine(Engine):
    """Base for product adapters; subclasses set PRODUCT and declare routes."""

    PRODUCT: str
    MIN_VERSION = "0.0.0"
    kind = "cli"

    @property
    def name(self) -> str:  # type: ignore[override]  # read-only: always the product
        """Name the engine after its product."""
        return self.PRODUCT

    def binary(self) -> Path | None:
        """Find the executable: env override, then the bundled wheel, then PATH."""
        override = os.environ.get(f"MCRUFT_{self.PRODUCT.upper()}_CLI")
        path: Path | None
        if override:
            path = Path(override).expanduser().absolute()
        else:
            package = f"mcruft_{self.PRODUCT}_bin"
            try:
                path = Path(importlib.import_module(package).BIN).absolute()
            except ModuleNotFoundError as exc:
                if exc.name != package:
                    raise
                found = shutil.which(f"{self.PRODUCT}-cli")
                path = Path(found).absolute() if found else None
        return path if path and path.is_file() and os.access(path, os.X_OK) else None

    def available(self) -> bool:
        return self.binary() is not None

    def version(self) -> str | None:
        binary = self.binary()
        return parse_version(run_cli([binary, "--version"]).stdout) if binary else None

    def report(self, op: str, policy: Policy, outputs: list[Path] | None = None) -> Report:
        """Start a report, warning when the CLI is older than the tested minimum."""
        current = self.version()
        report = Report(op, policy, self.name, current, outputs or [])
        if current and release_tuple(current) < release_tuple(self.MIN_VERSION):
            report.warnings.append(f"{self.name} {current} is older than {self.MIN_VERSION}")
        return report

    def check_route(self, op: str, src: Path, dst: Path, policy: Policy) -> None:
        """Raise UnsupportedRoute unless this engine declares the file operation."""
        if op in ("inspect", "frames", "probe") or not any(
            c.matches(op, src.suffix[1:], dst.suffix[1:], policy) for c in self.capabilities()
        ):
            raise UnsupportedRoute(f"{self.name}: {op} {src.suffix} -> {dst.suffix} ({policy})")

    def call(self, args: Sequence[str | Path], report: Report | None = None) -> str:
        """Run the CLI, copy its warnings into `report`, and return stdout."""
        binary = self.binary()
        if binary is None:
            raise EngineUnavailable(f"Missing {self.PRODUCT}-cli")
        result = run_cli([binary, *args])
        if report is not None:
            for value in json_values(result.stdout):
                report.warnings.extend(json_warnings(value))
            report.warnings.extend(
                line.removeprefix("warning: ")
                for line in result.stderr.splitlines()
                if line.startswith("warning: ")
            )
        return result.stdout

    async def session(
        self, read_root: Path, write_root: Path, extra_args: list[str] | None = None
    ) -> McpSession:
        """Open an MCP session confined to the given read and write folders."""
        binary = self.binary()
        if binary is None:
            raise EngineUnavailable(f"Missing {self.PRODUCT}-cli")
        return await McpSession().open(binary, read_root, write_root, extra_args)
