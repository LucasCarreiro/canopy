from __future__ import annotations

import json
from dataclasses import dataclass, replace

from canopy.model import Kind, Node

FORMATS = ("text", "markdown", "json")
UNITS = ("B", "KiB", "MiB", "GiB", "TiB", "PiB")

DIRECTORY_STYLE = "1;34"
LINK_STYLE = "36"
SIZE_STYLE = "2"
ERROR_STYLE = "31"


@dataclass(frozen=True)
class Connectors:
    branch: str
    last: str
    pipe: str
    blank: str


UNICODE = Connectors("├── ", "└── ", "│   ", "    ")
ASCII = Connectors("|-- ", "`-- ", "|   ", "    ")


@dataclass(frozen=True)
class Theme:
    enabled: bool = False

    def paint(self, text: str, style: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{style}m{text}\033[0m"


PLAIN = Theme(False)
COLOR = Theme(True)


def human_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in UNITS[1:]:
        value /= 1024
        if round(value, 1) < 1024 or unit == UNITS[-1]:
            return f"{value:.1f} {unit}"
    return f"{size} B"


def printable(text: str) -> str:
    if text.isprintable():
        return text
    return "".join(char if char.isprintable() else repr(char)[1:-1] for char in text)


def plural(count: int, singular: str, many: str) -> str:
    return f"{count} {singular if count == 1 else many}"


def directory_name(node: Node) -> str:
    name = printable(node.name)
    return name if name.endswith("/") else name + "/"


def summary(root: Node, dirs_only: bool = False) -> str:
    directories, files = root.counts()
    parts = [plural(directories, "directory", "directories")]
    if not dirs_only:
        parts.append(plural(files, "file", "files"))
    return ", ".join(parts)


@dataclass(frozen=True)
class Renderer:
    connectors: Connectors = UNICODE
    show_size: bool = False
    show_summary: bool = True
    dirs_only: bool = False
    theme: Theme = PLAIN

    def label(self, node: Node) -> str:
        paint = self.theme.paint
        if node.is_dir:
            text = paint(directory_name(node), DIRECTORY_STYLE)
        elif node.kind is Kind.SYMLINK:
            text = f"{paint(printable(node.name), LINK_STYLE)} -> {printable(node.target or '')}"
        else:
            text = printable(node.name)
        if self.show_size and node.kind is not Kind.SYMLINK:
            text += " " + paint(f"({human_size(node.size)})", SIZE_STYLE)
        if node.error:
            text += " " + paint(f"[{node.error}]", ERROR_STYLE)
        return text

    def lines(self, root: Node) -> list[str]:
        result = [self.label(root)]
        self._branch(root, "", result)
        return result

    def _branch(self, node: Node, prefix: str, result: list[str]) -> None:
        last_index = len(node.children) - 1
        for index, child in enumerate(node.children):
            is_last = index == last_index
            connector = self.connectors.last if is_last else self.connectors.branch
            result.append(prefix + connector + self.label(child))
            if child.children:
                extension = self.connectors.blank if is_last else self.connectors.pipe
                self._branch(child, prefix + extension, result)

    def text(self, root: Node) -> str:
        lines = self.lines(root)
        if self.show_summary:
            lines += ["", summary(root, self.dirs_only)]
        return "\n".join(lines) + "\n"

    def markdown(self, root: Node) -> str:
        body = replace(self, theme=PLAIN).text(root)
        return f"```text\n{body}```\n"

    def json(self, root: Node) -> str:
        directories, files = root.counts()
        payload: dict[str, object] = {"directories": directories}
        if not self.dirs_only:
            payload["files"] = files
        payload["tree"] = root.to_dict()
        encoded = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        return encoded.encode("utf-8", "backslashreplace").decode("utf-8")

    def render(self, root: Node, fmt: str = "text") -> str:
        if fmt == "json":
            return self.json(root)
        if fmt == "markdown":
            return self.markdown(root)
        if fmt == "text":
            return self.text(root)
        raise ValueError(f"unknown format: {fmt}")
