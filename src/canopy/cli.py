from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import NoReturn, Sequence, TextIO

from canopy import __version__
from canopy.render import ASCII, COLOR, FORMATS, PLAIN, UNICODE, Renderer, directory_name, summary
from canopy.scanner import SORT_KEYS, ScanError, ScanOptions, Scanner

PROG = "canopy"
SUFFIX_FORMATS = {".md": "markdown", ".markdown": "markdown", ".json": "json"}
EXAMPLES = "\n".join(
    [
        "examples:",
        "  canopy                       draw the current directory",
        "  canopy src -L 2              stop two levels below src/",
        "  canopy -g -x '*.lock'        honor .gitignore and skip lock files",
        "  canopy -s --sort size        show sizes, largest entries first",
        "  canopy -o TREE.md            save a Markdown code block for a README",
        "  canopy -f json | jq .files   feed the tree to another program",
    ]
)


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a whole number, got '{value}'") from None
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {number}")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Draw a directory as a tree for your terminal, a README or another program.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("root", nargs="?", default=".", help="directory to draw (default: the current directory)")
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")

    shown = parser.add_argument_group("what to show")
    shown.add_argument("-d", "--dirs-only", action="store_true", help="list directories only")
    shown.add_argument(
        "-a", "--all", dest="show_hidden", action="store_true", help="include hidden entries (names starting with a dot)"
    )
    shown.add_argument("-L", "--max-depth", type=positive_int, metavar="N", help="go at most N levels below the root")
    shown.add_argument(
        "-x",
        "--exclude",
        action="append",
        default=[],
        metavar="PATTERN",
        help="skip entries that match a .gitignore-style pattern (repeat for more)",
    )
    shown.add_argument(
        "-g", "--gitignore", action="store_true", help="skip everything the .gitignore files in the tree ignore"
    )

    order = parser.add_argument_group("ordering")
    order.add_argument(
        "--sort",
        choices=SORT_KEYS,
        default="name",
        help="order entries by name (A to Z, the default), size (largest first) or time (newest first)",
    )
    order.add_argument("-r", "--reverse", action="store_true", help="reverse the order")
    order.add_argument(
        "--mixed",
        dest="dirs_first",
        action="store_false",
        help="mix directories and files instead of listing directories first",
    )

    output = parser.add_argument_group("output")
    output.add_argument("-s", "--size", action="store_true", help="show file sizes and directory totals")
    output.add_argument("--ascii", action="store_true", help="draw the branches with plain ASCII characters")
    output.add_argument(
        "--no-summary", dest="show_summary", action="store_false", help="leave out the closing line with the counts"
    )
    output.add_argument(
        "-f",
        "--format",
        choices=FORMATS,
        help="text, markdown or json (default: text, or guessed from the --output extension)",
    )
    output.add_argument("-o", "--output", type=Path, metavar="FILE", help="save the tree to FILE instead of printing it")
    output.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="color names in text output (default: auto, which respects NO_COLOR)",
    )
    return parser


def infer_format(output: Path | None) -> str:
    if output is None:
        return "text"
    return SUFFIX_FORMATS.get(output.suffix.lower(), "text")


def wants_color(choice: str, stream: TextIO) -> bool:
    if choice != "auto":
        return choice == "always"
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def can_draw_unicode(stream: TextIO) -> bool:
    encoding = getattr(stream, "encoding", None) or "utf-8"
    try:
        "├└│─".encode(encoding)
    except (LookupError, UnicodeEncodeError):
        return False
    return True


def options_from(args: argparse.Namespace, fmt: str) -> ScanOptions:
    skip = frozenset({os.path.realpath(args.output)}) if args.output else frozenset()
    return ScanOptions(
        dirs_only=args.dirs_only,
        max_depth=args.max_depth,
        show_hidden=args.show_hidden,
        exclude=tuple(args.exclude),
        use_gitignore=args.gitignore,
        sort_by=args.sort,
        reverse=args.reverse,
        dirs_first=args.dirs_first,
        measure=args.size or fmt == "json",
        skip=skip,
    )


def fail(message: str) -> int:
    sys.stderr.write(f"{PROG}: error: {message}\n")
    return 1


def emit(content: str) -> int:
    try:
        sys.stdout.write(content)
        sys.stdout.flush()
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = args.format or infer_format(args.output)
    try:
        tree = Scanner(options_from(args, fmt)).scan(args.root)
    except ScanError as exc:
        return fail(str(exc))

    to_file = args.output is not None
    plain_only = args.ascii or (not to_file and not can_draw_unicode(sys.stdout))
    renderer = Renderer(
        connectors=ASCII if plain_only else UNICODE,
        show_size=args.size,
        show_summary=args.show_summary,
        dirs_only=args.dirs_only,
        theme=COLOR if not to_file and fmt == "text" and wants_color(args.color, sys.stdout) else PLAIN,
    )
    content = renderer.render(tree, fmt)

    if not to_file:
        return emit(content)
    try:
        args.output.write_text(content, encoding="utf-8", errors="backslashreplace")
    except OSError as exc:
        return fail(f"cannot write '{args.output}': {(exc.strerror or str(exc)).lower()}")
    return emit(f"Saved {directory_name(tree)} to {args.output} ({summary(tree, args.dirs_only)})\n")


def run() -> NoReturn:
    sys.exit(main())
