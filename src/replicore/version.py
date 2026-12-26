"""Which code made a saved file, so old files are never mistaken for new ones."""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Callable
from importlib.metadata import version as installed
from importlib.util import find_spec, resolve_name
from pathlib import Path

import replicore

# This module imports every stage, only to say which are in service. Whoever asks names the stages that matter to them.
NOT_FOLLOWED = {"replicore.stages"}
INSTALLED = ("av", "mujoco", "numpy", "opencv-python-headless", "scipy")
VERSIONS = {name: installed(name) for name in INSTALLED}  # read once, because an upgrade doesn't change what is loaded


class CodeChanged(RuntimeError):
    """A file was edited while the program was running, so what it says may not be what is running."""


def code_of(*functions: Callable) -> str:
    """A short fingerprint of the modules these functions live in, everything those import from the same package, and the
    versions of the installed packages.

    It doesn't notice an edit that keeps the file's old time.
    """
    named = [(f.__module__, f.__qualname__) for f in functions], sorted(VERSIONS.items())
    digest = hashlib.sha256(repr(named).encode())
    for name, source in sorted(modules_of(*functions).items()):
        digest.update(name.encode() + hashlib.sha256(source).digest())
    return digest.hexdigest()[:12]


def check_unedited(file: Path) -> None:
    if file.stat().st_mtime > replicore.STARTED:
        raise CodeChanged(f"{file} was edited after this program started, so its work can't be labelled. Start it again.")


def modules_of(*functions: Callable) -> dict[str, bytes]:
    todo, sources = [f.__module__ for f in functions], {}
    while todo:
        name = todo.pop()
        if name in sources or name in NOT_FOLLOWED or not (spec := find_spec(name)) or not spec.origin:
            continue
        file = Path(spec.origin)
        check_unedited(file)
        sources[name] = file.read_bytes().replace(b"\r\n", b"\n")  # Git may change these
        todo += _imports(sources[name], name, spec.parent)
        todo += [above] if (above := name.rpartition(".")[0]) else []  # Python runs a package's own file before what's in it
    return sources


def _imports(source: bytes, module: str, package: str) -> list[str]:
    """Every module of the same top-level package that this source imports, whether as a module or for its contents."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            found += [base, *(f"{base}.{a.name}" for a in node.names if _is_package(base))]
    return [name for name in found if name.split(".")[0] == module.split(".")[0]]


def _is_package(name: str) -> bool:
    spec = find_spec(name)
    return bool(spec and spec.submodule_search_locations)
