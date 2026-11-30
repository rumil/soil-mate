"""core/ must not import Home Assistant (decision D-003)."""

import ast
from pathlib import Path

CORE = Path(__file__).parents[2] / "custom_components" / "soil_mate" / "core"


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_core_has_no_homeassistant_imports() -> None:
    files = sorted(CORE.rglob("*.py"))
    assert files, "core package not found"
    offenders = {
        str(f.relative_to(CORE)): sorted(
            m for m in _imported_modules(f) if m.split(".")[0] == "homeassistant"
        )
        for f in files
    }
    assert not {k: v for k, v in offenders.items() if v}


def test_core_does_not_reach_up_into_ha_layer() -> None:
    for f in CORE.rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                # level 1 is the module's own package; each extra level climbs one directory.
                depth_inside_core = len(f.relative_to(CORE).parts) - 1
                assert node.level <= depth_inside_core + 1, f"{f.name} imports from outside core/"
