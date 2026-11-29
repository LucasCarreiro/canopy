import io
import json
import os
import subprocess
import sys

import pytest

from canopy import __version__
from canopy.cli import can_draw_unicode, infer_format, main, wants_color


def run(capsys, *args):
    code = main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"canopy {__version__}"


def test_module_entry_point(sample):
    completed = subprocess.run(
        [sys.executable, "-m", "canopy", str(sample), "--no-summary", "--color", "never"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines()[:2] == ["project/", "├── docs/"]


def test_ascii_fallback_when_the_terminal_cannot_draw_boxes(sample):
    completed = subprocess.run(
        [sys.executable, "-m", "canopy", str(sample), "--no-summary"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONIOENCODING": "ascii"},
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert "|-- docs/" in completed.stdout
    assert "`-- README.md" in completed.stdout


def test_help_lists_the_main_options(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    for option in ("--dirs-only", "--max-depth", "--gitignore", "--output", "--format", "--sort", "--size"):
        assert option in out


def test_draws_the_current_directory_by_default(sample, monkeypatch, capsys):
    monkeypatch.chdir(sample)
    code, out, err = run(capsys)
    assert code == 0
    assert err == ""
    assert out == (
        "project/\n"
        "├── docs/\n"
        "│   └── index.md\n"
        "├── src/\n"
        "│   ├── core/\n"
        "│   │   └── engine.py\n"
        "│   └── main.py\n"
        "├── app.py\n"
        "└── README.md\n"
        "\n"
        "3 directories, 5 files\n"
    )


def test_missing_directory(tmp_path, capsys):
    code, out, err = run(capsys, str(tmp_path / "ghost"))
    assert code == 1
    assert out == ""
    assert "canopy: error:" in err
    assert "does not exist" in err


def test_file_instead_of_directory(tmp_path, capsys):
    path = tmp_path / "notes.txt"
    path.write_text("x", encoding="utf-8")
    code, _, err = run(capsys, str(path))
    assert code == 1
    assert "is not a directory" in err


@pytest.mark.parametrize("value", ["0", "-2", "two"])
def test_invalid_depth(value, sample, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([str(sample), "-L", value])
    assert exit_info.value.code == 2
    assert "--max-depth" in capsys.readouterr().err


def test_invalid_sort_key(sample, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([str(sample), "--sort", "color"])
    assert exit_info.value.code == 2


def test_dirs_only(sample, capsys):
    code, out, _ = run(capsys, str(sample), "-d")
    assert code == 0
    assert out.splitlines() == ["project/", "├── docs/", "└── src/", "    └── core/", "", "3 directories"]


def test_max_depth(sample, capsys):
    _, out, _ = run(capsys, str(sample), "-L", "1", "--no-summary")
    assert out.splitlines() == ["project/", "├── docs/", "├── src/", "├── app.py", "└── README.md"]


def test_hidden_entries(sample, capsys):
    _, out, _ = run(capsys, str(sample), "-a", "-L", "1")
    assert "├── .cache/" in out
    assert "├── .env" in out


def test_exclude_can_be_repeated(sample, capsys):
    _, out, _ = run(capsys, str(sample), "-x", "*.md", "--exclude", "core", "--no-summary")
    assert out.splitlines() == ["project/", "├── docs/", "├── src/", "│   └── main.py", "└── app.py"]


def test_gitignore_flag(make_tree, capsys):
    root = make_tree({".gitignore": "*.log\nbuild/\n", "app.log": "", "build": {"x": ""}, "main.py": ""})
    _, plain, _ = run(capsys, str(root), "--no-summary")
    _, filtered, _ = run(capsys, str(root), "-g", "--no-summary")
    assert "app.log" in plain and "build/" in plain
    assert filtered.splitlines() == ["project/", "└── main.py"]


def test_sizes(make_tree, capsys):
    root = make_tree({"big.bin": b"x" * 2048, "small.txt": "abc"})
    _, out, _ = run(capsys, str(root), "-s", "--no-summary")
    assert out.splitlines() == ["project/ (2.0 KiB)", "├── big.bin (2.0 KiB)", "└── small.txt (3 B)"]


def test_sort_by_size_and_reverse(make_tree, capsys):
    root = make_tree({"a.txt": "1", "b.txt": "12345", "c.txt": "123"})
    _, by_size, _ = run(capsys, str(root), "--sort", "size", "--no-summary")
    _, reversed_size, _ = run(capsys, str(root), "--sort", "size", "-r", "--no-summary")
    assert [line[4:] for line in by_size.splitlines()[1:]] == ["b.txt", "c.txt", "a.txt"]
    assert [line[4:] for line in reversed_size.splitlines()[1:]] == ["a.txt", "c.txt", "b.txt"]


def test_mixed_order(make_tree, capsys):
    root = make_tree({"b.txt": "", "a": {}, "c": {}})
    _, out, _ = run(capsys, str(root), "--mixed", "--no-summary")
    assert out.splitlines() == ["project/", "├── a/", "├── b.txt", "└── c/"]


def test_ascii_flag(sample, capsys):
    _, out, _ = run(capsys, str(sample), "--ascii", "-L", "1", "--no-summary")
    assert out.splitlines()[-1] == "`-- README.md"
    assert "├" not in out


def test_color_always_and_never(sample, capsys):
    _, colored, _ = run(capsys, str(sample), "--color", "always")
    _, plain, _ = run(capsys, str(sample), "--color", "never")
    assert "\033[1;34mdocs/\033[0m" in colored
    assert "\033[" not in plain


def test_color_auto_respects_no_color(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    assert wants_color("auto", Terminal())
    assert not wants_color("auto", io.StringIO())
    monkeypatch.setenv("NO_COLOR", "1")
    assert not wants_color("auto", Terminal())
    assert wants_color("always", io.StringIO())
    assert not wants_color("never", Terminal())


def test_color_auto_is_off_for_dumb_terminals(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.setenv("TERM", "dumb")
    assert not wants_color("auto", Terminal())


def test_can_draw_unicode():
    assert can_draw_unicode(io.TextIOWrapper(io.BytesIO(), encoding="utf-8"))
    assert not can_draw_unicode(io.TextIOWrapper(io.BytesIO(), encoding="ascii"))
    assert not can_draw_unicode(io.TextIOWrapper(io.BytesIO(), encoding="latin-1"))


def test_infer_format(tmp_path):
    assert infer_format(None) == "text"
    assert infer_format(tmp_path / "TREE.md") == "markdown"
    assert infer_format(tmp_path / "tree.MARKDOWN") == "markdown"
    assert infer_format(tmp_path / "tree.json") == "json"
    assert infer_format(tmp_path / "tree.txt") == "text"
    assert infer_format(tmp_path / "tree") == "text"


def test_output_to_markdown_file(sample, capsys):
    target = sample / "TREE.md"
    code, out, _ = run(capsys, str(sample), "-o", str(target))
    assert code == 0
    assert out == f"Saved project/ to {target} (3 directories, 5 files)\n"
    content = target.read_text(encoding="utf-8")
    assert content.startswith("```text\nproject/\n├── docs/\n")
    assert content.endswith("\n3 directories, 5 files\n```\n")


def test_output_file_is_left_out_of_its_own_tree(sample, capsys):
    target = sample / "TREE.md"
    run(capsys, str(sample), "-o", str(target))
    run(capsys, str(sample), "-o", str(target))
    assert "TREE.md" not in target.read_text(encoding="utf-8")


def test_output_to_json_file(sample, tmp_path, capsys):
    target = tmp_path / "tree.json"
    code, _, _ = run(capsys, str(sample), "-o", str(target))
    assert code == 0
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["directories"] == 3
    assert data["files"] == 5
    assert data["tree"]["name"] == "project"
    assert data["tree"]["size"] > 0


def test_output_to_text_file_has_no_colors(sample, tmp_path, capsys):
    target = tmp_path / "tree.txt"
    run(capsys, str(sample), "-o", str(target), "--color", "always")
    content = target.read_text(encoding="utf-8")
    assert content.startswith("project/\n├── docs/")
    assert "\033[" not in content


def test_format_overrides_the_extension(sample, tmp_path, capsys):
    target = tmp_path / "tree.md"
    run(capsys, str(sample), "-o", str(target), "-f", "json")
    assert json.loads(target.read_text(encoding="utf-8"))["files"] == 5


def test_json_to_stdout(sample, capsys):
    code, out, _ = run(capsys, str(sample), "-f", "json", "-L", "1", "--color", "always")
    assert code == 0
    data = json.loads(out)
    src = next(child for child in data["tree"]["children"] if child["name"] == "src")
    assert src["truncated"] is True
    assert src["size"] == len("x = 1\n")


def test_markdown_to_stdout(sample, capsys):
    _, out, _ = run(capsys, str(sample), "-f", "markdown", "--no-summary", "--color", "always")
    assert out.startswith("```text\nproject/\n")
    assert out.endswith("└── README.md\n```\n")
    assert "\033[" not in out


def test_unwritable_output(sample, tmp_path, capsys):
    target = tmp_path / "missing" / "tree.md"
    code, out, err = run(capsys, str(sample), "-o", str(target))
    assert code == 1
    assert out == ""
    assert "cannot write" in err
    assert "no such file or directory" in err


def test_console_script_is_installed():
    scripts = os.path.dirname(sys.executable)
    name = "canopy.exe" if os.name == "nt" else "canopy"
    path = os.path.join(scripts, name)
    if not os.path.exists(path):
        pytest.skip("console script not installed next to the interpreter")
    completed = subprocess.run([path, "--version"], capture_output=True, text=True, check=False)
    assert completed.stdout.strip() == f"canopy {__version__}"
