"""Architecture rules, enforced so they survive future contributions."""

from __future__ import annotations

import ast
from pathlib import Path

COMPONENT = Path(__file__).parent.parent / "custom_components" / "amc_cloud"
CLIENT = COMPONENT / "client"


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level
            modules.add(f"{prefix}{node.module or ''}")
            modules.update(f"{prefix}{node.module or ''}.{alias.name}" for alias in node.names)
    return modules


def test_client_does_not_import_home_assistant() -> None:
    for path in CLIENT.rglob("*.py"):
        offenders = {m for m in imported_modules(path) if m.split(".")[0] == "homeassistant"}
        assert not offenders, f"{path.relative_to(COMPONENT)} imports {offenders}"


def test_integration_does_not_depend_on_a_protocol_version() -> None:
    for path in COMPONENT.glob("*.py"):
        offenders = {m for m in imported_modules(path) if ".protocols" in m}
        assert not offenders, f"{path.name} imports {offenders}"
