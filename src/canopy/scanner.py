from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from canopy.ignore import IGNORE_FILE, IgnoreRules
from canopy.model import Kind, Node

SORT_KEYS = ("name", "size", "time")


class ScanError(Exception):
    pass


@dataclass(frozen=True)
class ScanOptions:
    dirs_only: bool = False
    max_depth: int | None = None
    show_hidden: bool = False
    exclude: tuple[str, ...] = ()
    use_gitignore: bool = False
    sort_by: str = "name"
    reverse: bool = False
    dirs_first: bool = True
    measure: bool = False
    skip: frozenset[str] = frozenset()


def _by_name(node: Node) -> tuple[str, str]:
    return node.name.casefold(), node.name


def _by_size(node: Node) -> tuple[int, str, str]:
    return -node.size, node.name.casefold(), node.name


def _by_time(node: Node) -> tuple[float, str, str]:
    return -node.modified, node.name.casefold(), node.name


SORTERS: dict[str, Callable[[Node], tuple]] = {
    "name": _by_name,
    "size": _by_size,
    "time": _by_time,
}


def _error_text(exc: OSError) -> str:
    if isinstance(exc, PermissionError):
        return "permission denied"
    return (exc.strerror or exc.__class__.__name__).lower()


class Scanner:
    def __init__(self, options: ScanOptions | None = None) -> None:
        self.options = options or ScanOptions()
        if self.options.sort_by not in SORTERS:
            raise ValueError(f"unknown sort key: {self.options.sort_by}")
        self.excluded = IgnoreRules.from_patterns(self.options.exclude)
        self.measure = self.options.measure or self.options.sort_by == "size"
        self.skip_names = {os.path.basename(path) for path in self.options.skip}

    def scan(self, root: str | os.PathLike[str]) -> Node:
        path = Path(root)
        if not path.exists():
            raise ScanError(f"'{root}' does not exist")
        if not path.is_dir():
            raise ScanError(f"'{root}' is not a directory")
        absolute = os.path.abspath(path)
        name = os.path.basename(absolute.rstrip(os.sep)) or absolute
        try:
            modified = path.stat().st_mtime
        except OSError:
            modified = 0.0
        node = Node(name=name, kind=Kind.DIRECTORY, modified=modified)
        rules = IgnoreRules.from_ancestors(Path(absolute)) if self.options.use_gitignore else IgnoreRules()
        self._fill(node, absolute, "", 1, rules)
        return node

    def _fill(self, node: Node, path: str, relative: str, depth: int, rules: IgnoreRules) -> None:
        if self.options.use_gitignore:
            rules = rules.with_file(Path(path, IGNORE_FILE), relative)
        try:
            with os.scandir(path) as iterator:
                entries = list(iterator)
        except OSError as exc:
            node.error = _error_text(exc)
            return
        children = []
        for entry in entries:
            child_relative = f"{relative}/{entry.name}" if relative else entry.name
            child = self._visit(entry, child_relative, depth, rules)
            if child is None:
                continue
            node.size += child.size
            if self.options.dirs_only and not child.is_dir:
                continue
            children.append(child)
        node.children = self._sorted(children)

    def _visit(self, entry: os.DirEntry[str], relative: str, depth: int, rules: IgnoreRules) -> Node | None:
        options = self.options
        name = entry.name
        if not options.show_hidden and name.startswith("."):
            return None
        if name in self.skip_names and os.path.realpath(entry.path) in options.skip:
            return None
        try:
            is_link = entry.is_symlink()
            is_dir = not is_link and entry.is_dir(follow_symlinks=False)
            info = entry.stat(follow_symlinks=False)
        except FileNotFoundError:
            return None
        except OSError as exc:
            return Node(name=name, kind=Kind.FILE, error=_error_text(exc))
        if options.use_gitignore and is_dir and name == ".git":
            return None
        if self.excluded.ignores(relative, is_dir) or rules.ignores(relative, is_dir):
            return None
        if is_link:
            try:
                target = os.readlink(entry.path)
            except OSError:
                target = "?"
            return Node(name=name, kind=Kind.SYMLINK, modified=info.st_mtime, target=target)
        if not is_dir:
            return Node(name=name, kind=Kind.FILE, size=info.st_size, modified=info.st_mtime)
        child = Node(name=name, kind=Kind.DIRECTORY, modified=info.st_mtime)
        limited = options.max_depth is not None and depth >= options.max_depth
        if limited and not self.measure:
            child.truncated = True
            return child
        self._fill(child, entry.path, relative, depth + 1, rules)
        if limited:
            child.children = []
            child.truncated = True
        return child

    def _sorted(self, nodes: list[Node]) -> list[Node]:
        ordered = sorted(nodes, key=SORTERS[self.options.sort_by], reverse=self.options.reverse)
        if self.options.dirs_first:
            ordered = [node for node in ordered if node.is_dir] + [node for node in ordered if not node.is_dir]
        return ordered


def scan(root: str | os.PathLike[str], options: ScanOptions | None = None) -> Node:
    return Scanner(options).scan(root)
