"""The Chroma HTTP server is the only door to chromadb's two open advisories.

GHSA-f4j7-r4q5-qw2c and GHSA-36p7-vc44-83pf (both CRITICAL, both with NO fixed chromadb
release as of 2026-11-28) are code injection through the Chroma **server's** REST API:
a collection created or updated with an embedding function that sets
``trust_remote_code``. This product never runs that server. It embeds
``chromadb.PersistentClient`` (no listener), or on Postgres does not use Chroma's store
at all; a remote server is reached only when ``CHROMA_SERVER_URL`` is set, which the
boot capability report logs at CRITICAL.

So the mitigation is structural, and these tests are what keeps it structural: nothing
under ``app/`` may start or import the Chroma server, and nothing may ask for
``trust_remote_code``. If one of them goes red, the advisories become reachable.
"""

from __future__ import annotations

import ast
import logging
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[3] / "app"

#: chromadb modules that build or run the HTTP listener.
_SERVER_MODULES = ("chromadb.server", "chromadb.app", "chromadb.cli")


def _python_files() -> list[Path]:
    files = sorted(APP.rglob("*.py"))
    assert files, f"no sources found under {APP}"
    return files


def test_no_module_imports_the_chroma_server() -> None:
    offenders: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                if name.startswith(_SERVER_MODULES):
                    offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno} {name}")
    assert offenders == [], offenders


def test_nothing_asks_for_trust_remote_code() -> None:
    offenders: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "trust_remote_code":
                offenders.append(f"{path.relative_to(APP.parent)}:{node.value.lineno}")
            if isinstance(node, ast.Constant) and node.value == "trust_remote_code":
                offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno}")
    assert offenders == [], offenders


@pytest.fixture
def loud(caplog):
    caplog.set_level(logging.INFO, logger="app.ops.capability_report")
    return caplog


def test_a_remote_server_names_both_advisories(loud, monkeypatch) -> None:
    from app.ops.capability_report import report_capabilities

    monkeypatch.setattr(
        "app.ops.capability_report.settings.chroma_server_url", "http://chroma:8000"
    )
    unmet = {c.setting: c for c in report_capabilities()}
    claim = unmet["chroma_server_url"]
    assert claim.level == logging.CRITICAL
    assert "GHSA-f4j7-r4q5-qw2c" in claim.consequence
    assert "GHSA-36p7-vc44-83pf" in claim.consequence
