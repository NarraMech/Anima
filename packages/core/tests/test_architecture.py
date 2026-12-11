from __future__ import annotations

import ast
import tomllib
from dataclasses import fields
from pathlib import Path

import anima.core as core
from anima.core.engine import MindContext

CORE_DIR = Path(__file__).resolve().parents[1] / "src" / "anima" / "core"
ALLOWED_STDLIB = {
    "__future__",
    "collections",
    "dataclasses",
    "enum",
    "heapq",
    "math",
    "re",
    "time",
    "types",
    "typing",
    "unicodedata",
    "uuid",
}
FORBIDDEN_EXTERNAL = {
    "anthropic",
    "asyncio",
    "datetime",
    "fastapi",
    "httpx",
    "jieba",
    "numpy",
    "openai",
    "random",
    "requests",
    "sqlite3",
}
LOWER_LAYERS = {
    "values",
    "events",
    "clock",
    "drivers",
    "world",
    "state",
    "memory",
    "perception",
    "actions",
}
INTERNAL_MODULES = {path.stem for path in CORE_DIR.glob("*.py")}


def import_violations(source: str, filename: str) -> list[str]:
    module_name = Path(filename).stem
    tree = ast.parse(source, filename=filename)
    failures: list[str] = []

    def check_absolute(imported: str, line: int) -> None:
        root = imported.split(".")[0]
        if root in FORBIDDEN_EXTERNAL:
            failures.append(f"{filename}:{line}: forbidden import {imported}")
            return
        if root == "anima":
            if module_name in LOWER_LAYERS:
                parts = imported.split(".")
                if imported in {"anima", "anima.core"} or "engine" in parts:
                    failures.append(f"{filename}:{line}: lower layer imports engine")
            return
        if root == "time" and filename != "drivers.py":
            failures.append(f"{filename}:{line}: time may only be imported in drivers.py")
            return
        if root not in ALLOWED_STDLIB:
            failures.append(f"{filename}:{line}: unlisted import {imported}")

    def check_relative(module: str, names: list[str], line: int) -> None:
        if module:
            root = module.split(".")[0]
            if root not in INTERNAL_MODULES:
                failures.append(f"{filename}:{line}: unknown relative import {module}")
            if module_name in LOWER_LAYERS and (root == "engine" or "engine" in module.split(".")):
                failures.append(f"{filename}:{line}: lower layer imports engine")
            if module_name in LOWER_LAYERS and "engine" in names:
                failures.append(f"{filename}:{line}: lower layer imports an engine name")
            return

        for name in names:
            if name not in INTERNAL_MODULES:
                failures.append(f"{filename}:{line}: unknown relative import {name}")
            if module_name in LOWER_LAYERS and name == "engine":
                failures.append(f"{filename}:{line}: lower layer imports engine")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                check_absolute(alias.name, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            names = [alias.name for alias in node.names]
            if node.level:
                check_relative(node.module or "", names, node.lineno)
                continue

            module = node.module or ""
            check_absolute(module, node.lineno)
            if module == "anima.core" and "engine" in names:
                check_absolute("anima.core.engine", node.lineno)

    return failures


def test_core_imports_are_stdlib_or_internal() -> None:
    failures: list[str] = []
    for path in CORE_DIR.glob("*.py"):
        failures.extend(import_violations(path.read_text(encoding="utf-8"), path.name))
    assert not failures, "\n".join(failures)


def test_architecture_negative_cases() -> None:
    assert import_violations("from .engine import Runtime", "state.py")
    assert import_violations("from . import engine", "memory.py")
    assert import_violations("from anima.core.engine import Runtime", "state.py")
    assert import_violations("from anima.core import engine", "state.py")
    assert import_violations("import anima.core", "state.py")
    assert import_violations("from anima import core", "state.py")
    assert import_violations("from anima.core import Runtime", "state.py")
    assert import_violations("import time", "state.py")
    assert import_violations("import fastapi", "engine.py")
    assert import_violations("from .world import engine", "state.py")


def test_core_dependencies_are_empty() -> None:
    data = tomllib.loads((CORE_DIR.parents[2] / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["dependencies"] == []


def test_mind_context_field_allowlist() -> None:
    assert {field.name for field in fields(MindContext)} == {
        "viewer",
        "now",
        "perception",
        "state",
        "memories",
        "working",
    }


def test_public_api_exports() -> None:
    expected = {
        "ActionIntent",
        "ActionResolution",
        "ActionStatus",
        "Audience",
        "BodyState",
        "CharacterState",
        "ClockTick",
        "Event",
        "EventKind",
        "InMemoryMemoryStore",
        "ManualClockDriver",
        "MemoryHit",
        "MemoryKind",
        "MemoryQuery",
        "MemoryRecord",
        "Mind",
        "MindContext",
        "Observation",
        "Perception",
        "Resolver",
        "Runtime",
        "ScheduledAction",
        "SimClock",
        "SimTime",
        "StateChange",
        "StateCoordinator",
        "StateDelta",
        "StateSuggestion",
        "TurnResult",
        "WallClockDriver",
        "WorldDelta",
        "WorldFact",
        "WorldState",
        "apply_delta",
        "assemble_working_context",
        "body_drift",
        "freeze_value",
        "lexical_score",
        "perceive",
        "strength_at",
    }
    assert set(core.__all__) == expected


def test_all_core_modules_have_docstrings() -> None:
    missing: list[str] = []
    for path in CORE_DIR.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if ast.get_docstring(tree) is None:
            missing.append(path.name)
    assert not missing, f"modules missing docstrings: {missing}"


def test_core_has_no_print_or_todo() -> None:
    failures: list[str] = []
    for path in CORE_DIR.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for marker in ("print(", "TODO"):
            if marker in text:
                failures.append(f"{path.name}: contains {marker}")
    assert not failures, "\n".join(failures)
