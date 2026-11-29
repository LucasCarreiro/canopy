import json

import pytest

from canopy.model import Kind, Node
from canopy.render import ASCII, COLOR, Renderer, human_size, plural, printable, summary


def directory(name, *children, **extra):
    return Node(name=name, kind=Kind.DIRECTORY, children=list(children), **extra)


def file(name, size=0, **extra):
    return Node(name=name, kind=Kind.FILE, size=size, **extra)


@pytest.fixture
def tree():
    return directory(
        "project",
        directory("docs", file("index.md", 120)),
        directory("src", directory("core", file("engine.py", 2048)), file("main.py", 10)),
        file("README.md", 900),
        size=3078,
    )


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (1, "1 B"),
        (1023, "1023 B"),
        (1024, "1.0 KiB"),
        (1536, "1.5 KiB"),
        (1024 * 1024 - 1, "1.0 MiB"),
        (5 * 1024**3, "5.0 GiB"),
        (3 * 1024**6, "3072.0 PiB"),
    ],
)
def test_human_size(size, expected):
    assert human_size(size) == expected


def test_plural():
    assert plural(1, "file", "files") == "1 file"
    assert plural(0, "file", "files") == "0 files"
    assert plural(2, "directory", "directories") == "2 directories"


def test_printable_escapes_control_characters():
    assert printable("plain name.txt") == "plain name.txt"
    assert printable("line\nbreak") == "line\\nbreak"
    assert printable("tab\there") == "tab\\there"
    assert printable("bad\udcffbyte") == "bad\\udcffbyte"


def test_text_tree(tree):
    expected = (
        "project/\n"
        "├── docs/\n"
        "│   └── index.md\n"
        "├── src/\n"
        "│   ├── core/\n"
        "│   │   └── engine.py\n"
        "│   └── main.py\n"
        "└── README.md\n"
        "\n"
        "3 directories, 4 files\n"
    )
    assert Renderer().text(tree) == expected


def test_ascii_tree(tree):
    expected = [
        "project/",
        "|-- docs/",
        "|   `-- index.md",
        "|-- src/",
        "|   |-- core/",
        "|   |   `-- engine.py",
        "|   `-- main.py",
        "`-- README.md",
    ]
    assert Renderer(connectors=ASCII).lines(tree) == expected


def test_no_line_has_trailing_spaces(tree):
    assert all(line == line.rstrip() for line in Renderer().lines(tree))


def test_summary_can_be_hidden(tree):
    text = Renderer(show_summary=False).text(tree)
    assert text.endswith("└── README.md\n")
    assert "files" not in text


def test_summary_counts():
    assert summary(directory("x", file("a"))) == "0 directories, 1 file"
    assert summary(directory("x", directory("y")), dirs_only=True) == "1 directory"


def test_sizes(tree):
    lines = Renderer(show_size=True).lines(tree)
    assert lines[0] == "project/ (3.0 KiB)"
    assert "│   │   └── engine.py (2.0 KiB)" in lines
    assert "└── README.md (900 B)" in lines


def test_symlink_label():
    root = directory("root", Node(name="latest", kind=Kind.SYMLINK, target="releases/v2"))
    assert Renderer(show_size=True).lines(root)[1] == "└── latest -> releases/v2"


def test_error_label():
    root = directory("root", directory("locked", error="permission denied"))
    assert Renderer().lines(root)[1] == "└── locked/ [permission denied]"


def test_filesystem_root_is_not_doubled():
    assert Renderer().lines(directory("/")) == ["/"]


def test_names_with_newlines_stay_on_one_line():
    root = directory("root", file("two\nlines.txt"))
    assert Renderer().lines(root) == ["root/", "└── two\\nlines.txt"]


def test_colors(tree):
    text = Renderer(theme=COLOR, show_size=True).text(tree)
    assert "\033[1;34mdocs/\033[0m" in text
    assert "\033[2m(900 B)\033[0m" in text
    assert "README.md" in text


def test_colors_are_off_by_default(tree):
    assert "\033[" not in Renderer().text(tree)


def test_symlink_and_error_colors():
    root = directory("r", directory("x", error="permission denied"), Node(name="l", kind=Kind.SYMLINK, target="t"))
    text = Renderer(theme=COLOR).text(root)
    assert "\033[31m[permission denied]\033[0m" in text
    assert "\033[36ml\033[0m -> t" in text


def test_markdown_wraps_the_tree_in_a_code_block(tree):
    output = Renderer(theme=COLOR).markdown(tree)
    assert output.startswith("```text\nproject/\n├── docs/\n")
    assert output.endswith("3 directories, 4 files\n```\n")
    assert "\033[" not in output


def test_json(tree):
    data = json.loads(Renderer().json(tree))
    assert data["directories"] == 3
    assert data["files"] == 4
    root = data["tree"]
    assert root["name"] == "project"
    assert root["type"] == "directory"
    assert root["size"] == 3078
    assert [child["name"] for child in root["children"]] == ["docs", "src", "README.md"]
    assert root["children"][2] == {"name": "README.md", "type": "file", "size": 900}


def test_json_marks_links_errors_and_truncation():
    root = directory(
        "r",
        directory("cut", truncated=True),
        directory("locked", error="permission denied"),
        Node(name="link", kind=Kind.SYMLINK, target="cut"),
    )
    children = json.loads(Renderer().json(root))["tree"]["children"]
    assert children[0] == {"name": "cut", "type": "directory", "size": 0, "truncated": True, "children": []}
    assert children[1]["error"] == "permission denied"
    assert children[2] == {"name": "link", "type": "symlink", "size": 0, "target": "cut"}


def test_json_dirs_only_leaves_out_the_file_count():
    data = json.loads(Renderer(dirs_only=True).json(directory("r", directory("a"))))
    assert data == {"directories": 1, "tree": data["tree"]}


def test_json_keeps_unicode_and_escapes_bad_bytes():
    output = Renderer().json(directory("r", file("café.txt"), file("bad\udcff")))
    assert "café.txt" in output
    data = json.loads(output)
    assert data["tree"]["children"][1]["name"] == "bad\udcff"


def test_render_dispatches_by_format(tree):
    renderer = Renderer()
    assert renderer.render(tree, "text") == renderer.text(tree)
    assert renderer.render(tree, "markdown") == renderer.markdown(tree)
    assert renderer.render(tree, "json") == renderer.json(tree)
    with pytest.raises(ValueError):
        renderer.render(tree, "yaml")
