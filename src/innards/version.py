"""Which code made a saved file, so old files are never mistaken for new ones."""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Callable
from importlib.util import find_spec, resolve_name
from pathlib import Path


def code_of(*functions: Callable) -> str:
    """A short fingerprint of the modules these functions live in and everything those import from the same package.

    It reads the files, not the running code, and doesn't cover installed packages such as OpenCV.
    """
    todo, files = [f.__module__ for f in functions], {}
    while todo:
        name = todo.pop()
        if name in files or not (spec := find_spec(name)) or not spec.origin:
            continue
        files[name] = Path(spec.origin).read_bytes().replace(b"\r\n", b"\n")  # Git may change these
        todo += _imports(files[name], name, spec.parent)
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + hashlib.sha256(files[name]).digest())
    return digest.hexdigest()[:12]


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
