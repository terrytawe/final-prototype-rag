"""The layer stands alone: no web framework, vector store client or language model in its code."""

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "auth"
ALLOWED = {"auth", "pydantic", "httpx", "jwt"}
# Framework integrations may import their framework, and nothing else may.
INTEGRATIONS = {"integrations/langchain.py": {"langchain_core"}}


def imported_roots(path: Path) -> set[str]:
    roots = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def foreign_imports(path: Path) -> set[str]:
    allowed = ALLOWED | INTEGRATIONS.get(path.relative_to(PACKAGE).as_posix(), set())
    return {root for root in imported_roots(path) if root not in sys.stdlib_module_names} - allowed


MODULES = sorted(PACKAGE.rglob("*.py"))


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.relative_to(PACKAGE).as_posix())
def test_module_imports_only_what_the_layer_allows(path):
    assert not foreign_imports(path)


def test_the_check_sees_the_whole_package():
    names = {p.relative_to(PACKAGE).as_posix() for p in MODULES}
    assert {
        "authorization_layer.py",
        "entitlements.py",
        "identity.py",
        "store_filter.py",
    } <= names


def test_the_check_catches_a_foreign_import(tmp_path):
    module = PACKAGE / "store_filter.py"
    planted = tmp_path / "planted.py"
    planted.write_text(module.read_text() + "\nimport chromadb\nfrom fastapi import Request\n")
    assert {"chromadb", "fastapi"} <= imported_roots(planted) - ALLOWED
