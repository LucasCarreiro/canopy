from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

IGNORE_FILE = ".gitignore"


@dataclass(frozen=True)
class Rule:
    pattern: str
    regex: re.Pattern[str]
    base: str = ""
    negated: bool = False
    directory_only: bool = False
    anchored: bool = False
    outer: str = ""

    def matches(self, relative: str, is_dir: bool) -> bool:
        if self.directory_only and not is_dir:
            return False
        if self.outer:
            relative = f"{self.outer}/{relative}"
        elif self.base:
            prefix = self.base + "/"
            if not relative.startswith(prefix):
                return False
            relative = relative[len(prefix):]
        target = relative if self.anchored else relative.rpartition("/")[2]
        return self.regex.fullmatch(target) is not None


def translate(pattern: str) -> str:
    parts: list[str] = []
    index = 0
    length = len(pattern)
    while index < length:
        char = pattern[index]
        if pattern.startswith("**/", index) and (index == 0 or pattern[index - 1] == "/"):
            parts.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("/**", index) and index + 3 == length:
            parts.append("/.*")
            index += 3
        elif char == "*":
            while index < length and pattern[index] == "*":
                index += 1
            parts.append("[^/]*")
        elif char == "?":
            parts.append("[^/]")
            index += 1
        elif char == "[":
            closing = _class_end(pattern, index)
            if closing is None:
                parts.append(re.escape(char))
                index += 1
            else:
                parts.append(_char_class(pattern[index + 1:closing]))
                index = closing + 1
        elif char == "\\" and index + 1 < length:
            parts.append(re.escape(pattern[index + 1]))
            index += 2
        else:
            parts.append(re.escape(char))
            index += 1
    return "".join(parts)


def _class_end(pattern: str, start: int) -> int | None:
    position = start + 1
    if position < len(pattern) and pattern[position] == "!":
        position += 1
    if position < len(pattern) and pattern[position] == "]":
        position += 1
    closing = pattern.find("]", position)
    return None if closing == -1 else closing


def _char_class(body: str) -> str:
    negated = body.startswith("!")
    if negated:
        body = body[1:]
    body = body.replace("\\", "\\\\")
    if not negated and body.startswith("^"):
        body = "\\" + body
    return f"[{'^' if negated else ''}{body}]"


def _strip_trailing_spaces(text: str) -> str:
    stripped = text.rstrip(" ")
    if len(stripped) < len(text) and stripped.endswith("\\"):
        return stripped + " "
    return stripped


def _is_repository_top(folder: Path) -> bool:
    try:
        return (folder / ".git").exists()
    except OSError:
        return False


def parse_rule(line: str, base: str = "", outer: str = "") -> Rule | None:
    text = _strip_trailing_spaces(line.rstrip("\r\n"))
    if not text or text.startswith("#"):
        return None
    negated = text.startswith("!")
    if negated:
        text = text[1:]
    elif text.startswith(("\\!", "\\#")):
        text = text[1:]
    directory_only = text.endswith("/")
    text = text.rstrip("/")
    anchored = "/" in text
    text = text.lstrip("/")
    if not text:
        return None
    return Rule(
        pattern=line.strip(),
        regex=re.compile(translate(text), re.DOTALL),
        base=base,
        negated=negated,
        directory_only=directory_only,
        anchored=anchored,
        outer=outer,
    )


class IgnoreRules:
    def __init__(self, rules: Iterable[Rule] = ()) -> None:
        self.rules: tuple[Rule, ...] = tuple(rules)

    @classmethod
    def from_patterns(cls, patterns: Iterable[str], base: str = "", outer: str = "") -> IgnoreRules:
        return cls(rule for rule in (parse_rule(pattern, base, outer) for pattern in patterns) if rule)

    def with_file(self, path: Path, base: str = "", outer: str = "") -> IgnoreRules:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return self
        added = IgnoreRules.from_patterns(text.splitlines(), base, outer)
        if not added:
            return self
        return IgnoreRules(self.rules + added.rules)

    def ignores(self, relative: str, is_dir: bool) -> bool:
        for rule in reversed(self.rules):
            if rule.matches(relative, is_dir):
                return not rule.negated
        return False

    @classmethod
    def from_ancestors(cls, folder: Path) -> IgnoreRules:
        folder = Path(folder)
        chain = [folder, *folder.parents]
        top = next((candidate for candidate in chain if _is_repository_top(candidate)), None)
        if top is None or top == folder:
            return cls()
        rules = cls()
        for ancestor in reversed(chain[1:chain.index(top) + 1]):
            rules = rules.with_file(ancestor / IGNORE_FILE, outer=folder.relative_to(ancestor).as_posix())
        return rules

    def __len__(self) -> int:
        return len(self.rules)

    def __bool__(self) -> bool:
        return bool(self.rules)
