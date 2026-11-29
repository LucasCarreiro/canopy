from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterator


class Kind(str, Enum):
    DIRECTORY = "directory"
    FILE = "file"
    SYMLINK = "symlink"


@dataclass
class Node:
    name: str
    kind: Kind
    size: int = 0
    modified: float = 0.0
    children: list[Node] = field(default_factory=list)
    target: str | None = None
    error: str | None = None
    truncated: bool = False

    @property
    def is_dir(self) -> bool:
        return self.kind is Kind.DIRECTORY

    def walk(self) -> Iterator[Node]:
        for child in self.children:
            yield child
            yield from child.walk()

    def counts(self) -> tuple[int, int]:
        directories = files = 0
        for node in self.walk():
            if node.is_dir:
                directories += 1
            else:
                files += 1
        return directories, files

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"name": self.name, "type": self.kind.value, "size": self.size}
        if self.target is not None:
            data["target"] = self.target
        if self.error is not None:
            data["error"] = self.error
        if self.is_dir:
            if self.truncated:
                data["truncated"] = True
            data["children"] = [child.to_dict() for child in self.children]
        return data
