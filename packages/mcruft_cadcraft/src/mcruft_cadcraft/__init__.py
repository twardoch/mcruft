# this_file: packages/mcruft_cadcraft/src/mcruft_cadcraft/__init__.py
"""mcruft engine for CADCraft, driven through `cadcraft-cli`."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from mcruft.engines.document import DocumentEngine
from mcruft.engines.lib import engine as lib
from mcruft.report import Loss, Report

try:
    from .__version__ import __version__ as __version__
except ImportError:
    from importlib.metadata import version

    __version__ = version("mcruft-cadcraft")


class CadcraftEngine(DocumentEngine):
    """Declare the CADCraft routes; page 0 is the model space, then come the layouts."""

    PRODUCT = "cadcraft"
    MIN_VERSION = "0.22.1"
    SOURCES = ("dxf", "dwg")
    CONVERSIONS = (("dxf", "dwg"), ("dwg", "dxf"))

    def export_pdf(self, src: Path, dst: Path, report: Report) -> None:
        # `convert` draws only the model space; `publish` writes one PDF per sheet.
        with TemporaryDirectory(dir=dst.parent) as directory:
            target = json.dumps({"path": str(Path(directory).absolute() / "sheet.pdf")})
            sheets = json.loads(self.call(["run", src, "--cmd", f"publish {target}"], report))
            parts = [Path(sheet["path"]) for sheet in sheets["sheets"]]
            lib.run("combine", parts[0], dst, policy="editable", paths=parts)
        report.losses.append(Loss("fonts", "text in CAD stroke fonts becomes lines"))


engine = CadcraftEngine()
