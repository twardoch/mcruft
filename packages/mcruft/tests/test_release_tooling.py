# this_file: packages/mcruft/tests/test_release_tooling.py
import builtins
import importlib
import os
import subprocess
from importlib.metadata import version
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
GUARD = ROOT / "lib/guard.sh"
MODULES = ["mcruft"] + [path.parent.name for path in (ROOT / "packages").glob("*/pyproject.toml")]


@pytest.mark.parametrize("script", ["build", "release", "publish"])
@pytest.mark.parametrize("option", ["--help", "--dry-run"])
def test_lifecycle_preview_when_requested_then_never_calls_tools(tmp_path, script, option):
    for tool in ["git", "gh", "uv", "uvx"]:
        stub = tmp_path / tool
        stub.write_text("#!/bin/sh\necho 'unexpected external call' >&2\nexit 99\n")
        stub.chmod(0o755)
    result = subprocess.run(
        ["bash", str(ROOT / f"{script}.sh"), option],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "unexpected external call" not in result.stderr
    assert result.stdout


def test_installer_uses_system_editables_and_bypasses_exclusions(tmp_path):
    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
    uv.chmod(0o755)
    result = subprocess.run(
        ["bash", str(ROOT / "install.sh"), "--dry-run"],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        check=True,
        capture_output=True,
        text=True,
    )
    lines = result.stdout.splitlines()
    assert lines[0] == str(ROOT)
    assert lines[1:7] == ["pip", "install", "--system", "--upgrade", "-e", ".[all]"]
    assert "--no-config" in lines
    assert lines.count("-e") == 6
    assert ["--group", "dev"] == lines[lines.index("--group") : lines.index("--group") + 2]
    assert lines[-1] == "--dry-run"


@pytest.mark.parametrize("module", MODULES)
@pytest.mark.parametrize("fallback", [False, True])
def test_package_version_when_generated_or_missing_then_exposed(module, fallback, monkeypatch):
    package = importlib.import_module(module)
    if fallback:
        original_import = builtins.__import__

        def without_generated(name, *args, **kwargs):
            if name == "__version__":
                raise ImportError("simulate source checkout without generated version")
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", without_generated)
    try:
        assert importlib.reload(package).__version__ == version(module.replace("_", "-"))
    finally:
        monkeypatch.undo()
        importlib.reload(package)


def test_guards_when_dirty_or_untagged_then_refuse(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    def guard(name):
        return subprocess.run(
            ["bash", "-c", 'source "$1"; "$2"', "bash", str(GUARD), name],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
        )

    git("init")
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "--allow-empty",
        "-m",
        "test",
    )
    assert guard("require_clean").returncode == 0
    assert guard("require_tagged_head").returncode != 0
    git("tag", "v1.2.3rc1")
    assert guard("require_tagged_head").returncode != 0
    git("tag", "v1.2.3")
    assert guard("require_tagged_head").stdout.strip() == "v1.2.3"
    (tmp_path / "dirty.txt").write_text("uncommitted")
    result = guard("require_clean")
    assert result.returncode != 0 and "?? dirty.txt" in result.stderr


def test_release_notes_when_tag_has_section_then_prints_only_it(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(
        "## Unreleased\n\n## v1.2.3 (2026-01-02)\n\n- New\n\n## v1.2.2 (2026-01-01)\n\n- Old\n"
    )

    def notes(tag):
        command = ["bash", "-c", 'source "$1"; release_notes "$2"', "bash", str(GUARD), tag]
        return subprocess.run(
            command, cwd=tmp_path, check=True, capture_output=True, text=True
        ).stdout.strip()

    assert notes("v1.2.3") == "- New"
    assert notes("v9.9.9") == ""


@pytest.fixture
def stranded(tmp_path):
    """Set up a tagged release whose push failed because `origin` had moved on."""

    def git(*args, cwd="work"):
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
        return subprocess.run(
            ["git", *identity, *args],
            cwd=tmp_path / cwd,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(message, cwd="work", **files):
        for name, text in files.items():
            (tmp_path / cwd / name).write_text(text)
        git("add", ".", cwd=cwd)
        git("commit", "--allow-empty", "-m", message, cwd=cwd)

    def retry():
        # Run the printed text as a user would paste it, without `set -e`.
        script = 'source "$1"; text=$(push_retry v1.2.3); set +e; eval "$text"'
        return subprocess.run(
            ["bash", "-c", script, "bash", str(GUARD)],
            cwd=tmp_path / "work",
            check=False,
            capture_output=True,
            text=True,
        )

    (tmp_path / "origin").mkdir()
    git("init", "--bare", "--initial-branch=main", cwd="origin")
    git("clone", "origin", "work", cwd=".")
    git("checkout", "-B", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    commit("base")
    git("push", "origin", "main")
    git("clone", "origin", "other", cwd=".")
    commit("v1.2.3", notes="stamped")
    git("tag", "-a", "v1.2.3", "-m", "v1.2.3")
    return git, commit, retry


def test_push_retry_when_origin_moved_on_then_finishes_release(stranded):
    git, commit, retry = stranded
    commit("docs [skip ci]", cwd="other")
    git("push", "origin", "main", cwd="other")
    assert retry().returncode == 0
    assert git("rev-parse", "v1.2.3^{commit}", cwd="origin") == git(
        "rev-parse", "main", cwd="origin"
    )
    history = git("log", "--format=%s", "main", cwd="origin").splitlines()
    assert history == ["v1.2.3", "docs [skip ci]", "base"]


def test_push_retry_when_rebase_conflicts_then_publishes_nothing(stranded):
    git, commit, retry = stranded
    commit("conflict", cwd="other", notes="different")
    git("push", "origin", "main", cwd="other")
    before = git("rev-parse", "v1.2.3")
    assert retry().returncode != 0
    assert git("tag", cwd="origin") == "" and git("rev-parse", "v1.2.3") == before


def test_push_retry_when_tag_had_arrived_then_changes_nothing(stranded):
    git, _, retry = stranded
    git("push", "origin", "main", "v1.2.3")
    before = git("rev-parse", "v1.2.3")
    assert retry().returncode == 0
    assert git("rev-parse", "v1.2.3") == before == git("rev-parse", "v1.2.3", cwd="origin")
